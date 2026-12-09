import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np

from test_boarding_history import history
from transit.transfer_risk import assess

START = datetime.fromisoformat("2026-10-28T08:00:00+05:30")


def plan(lines=(1, 2), times=(0, 15), walking=(0,), start=START, access=0):
    legs = []
    for i, (route, minute) in enumerate(zip(lines, times)):
        if i:
            legs.append(dict(mode="walk", seconds=walking[i-1]))
        t = start + timedelta(minutes=minute)
        legs.append(dict(mode="bus", route=str(route), route_id=str(route),
                         departure=t.isoformat(), arrival=(t+timedelta(minutes=10)).isoformat(),
                         seconds=600, source="timetable",
                         **{"from": dict(id=str(11+i), name=f"Platform {i}")}))
    return dict(legs=legs, departure=start.isoformat(), access_walk_seconds=access,
                duration_seconds=(times[-1]+10)*60, walk_seconds=sum(walking)+access,
                transfers=len(lines)-1)


def evaluate(records, *plans, cut=6, rank=True, buffer=90):
    f=SimpleNamespace(history=history(records), days=np.arange(cut,dtype='i4'),cut=cut)
    return assess(list(plans),f,buffer,rank=rank)


def days(*minutes):
    return {i:[t] for i,t in enumerate(minutes) if t is not None}


class RiskTest(unittest.TestCase):
    def test_same_median_different_risk_and_cost_keep_both_services(self):
        a, b = plan(), plan((3,4),(0,16))
        records = {(1,11):days(481,481,481,481,491,493),
                   (2,12):days(495,495,495,495,545,545),
                   (3,11):days(*([481]*6)),(4,12):days(*([496]*6))}
        self.assertEqual(evaluate(records,a,b),[b,a])
        c=a["transfer_risk"][0]
        self.assertEqual((c["on_time_days"],c["checked_days"],c["eligible_days"]),(4,6,6))
        self.assertAlmostEqual(c["probability"],4/6,places=3)
        self.assertEqual(c["recovery_days"],2)
        self.assertIn("selection_note",b)
        self.assertEqual(a["duration_seconds"],1500)
        self.assertEqual(a["legs"][-1]["departure"],"2026-10-28T08:15:00+05:30")
        self.assertEqual(evaluate(records,plan(),plan((3,4),(0,16)),rank=False)[0]["legs"][0]["route"],"1")

    def test_no_gps_is_unknown_and_cannot_promote_a_sparse_alternative(self):
        a,b=plan(),plan((3,4))
        self.assertEqual(evaluate({(1,11):days(491,492,493,494,495,496),
                                   (3,11):days(481,None,481)},a,b),[a,b])
        risk=b["transfer_risk"][0]
        self.assertEqual(risk["checked_days"],2)
        self.assertIsNone(risk["probability"])
        self.assertEqual(a["transfer_risk"][0]["recovery_days"],0)

    def test_actual_walk_buffer_and_alternative_ride_time_change_deadline(self):
        a=plan(walking=(60,),access=60)
        a["legs"][0]["boarding_routes"]=[dict(route_id="9",ride_seconds=720)]
        # 08:00:30 is too early to board. The slower alternative is ready at
        # 08:16. The regular ride at 08:02:30 is ready at exactly 08:15.
        records={(1,11):{d:[480,482] for d in range(6)},(9,11):days(481,481)}
        c=evaluate(records,a)[0]["transfer_risk"][0]
        self.assertEqual(c["on_time_days"],4)
        self.assertEqual(evaluate(records,plan(walking=(60,),access=60),buffer=91)[0]["transfer_risk"][0]["on_time_days"],0)

    def test_second_change_carries_forward_each_days_actual_next_pickup(self):
        a=plan((1,2,3),(0,15,30),(0,0))
        records={(1,11):days(*([481]*6)),(2,12):days(494,494,494,494,502,None)}
        c,d=evaluate(records,a)[0]["transfer_risk"]
        self.assertEqual(c["on_time_days"],6)
        self.assertEqual((d["on_time_days"],d["checked_days"]),(4,5))

    def test_midnight_does_not_use_held_out_morning(self):
        a=plan(start=START.replace(hour=23,minute=55))
        r=evaluate({(1,11):days(None,1,1,1,1,1,1)},a)[0]["transfer_risk"][0]
        self.assertEqual(r["eligible_days"],5)
        self.assertEqual(r["checked_days"],5)
        self.assertEqual(r["on_time_days"],0)

    def test_evening_can_use_observations_before_last_midnight(self):
        a=plan(start=START.replace(hour=21))
        c=evaluate({(1,11):days(1260,1260,1260,1260,1260,1285)},a)[0]["transfer_risk"][0]
        self.assertEqual((c["checked_days"],c["on_time_days"]),(6,5))
        self.assertEqual(c["recovery_days"],0)
        self.assertTrue(c["late_ready_at"].startswith("2026-10-28T21:37:"))

    def test_frequent_later_services_can_make_an_occasional_miss_cheap(self):
        a,b=plan(),plan((3,4),(0,16))
        records={(1,11):days(481,481,481,481,484,484),
                 (2,12):days(495,495,495,495,497,497),
                 (3,11):days(*([481]*6)),(4,12):days(*([556]*6))}
        self.assertIs(evaluate(records,a,b)[0],a)

    def test_disjoint_coverage_does_not_promote_an_alternative(self):
        a,b=plan(),plan((3,),(15,),())
        records={(1,11):days(486,486,486,486),
                 (2,12):days(530,530,530,530),
                 (3,11):days(None,None,490,490,490,490)}
        self.assertIs(evaluate(records,a,b)[0],a)

    def test_missing_history_does_not_count_as_a_cancellation(self):
        a=plan()
        c=evaluate({},a)[0]["transfer_risk"][0]
        self.assertEqual((c["checked_days"],c["on_time_days"]),(0,0))
        self.assertIsNone(c["probability"])
        self.assertIsNone(c["late_ready_at"])

    def test_live_leader_and_uncertain_crossings_are_protected(self):
        records={(1,11):days(*([500]*6)),(3,11):days(*([480]*6))}
        for live in [True,False]:
            a,b=plan(),plan((3,),(20,),())
            if live:
                a["legs"][0]["boarding_position"]={"seconds":0}
            else:
                b["legs"].append(dict(mode="walk",possible_barrier=True,seconds=0))
            self.assertIs(evaluate(records,a,b)[0],a)
            if live:
                self.assertFalse(a.get("transfer_risk"))

    def test_no_history_keeps_original_objects(self):
        plans=[plan()]
        self.assertIs(assess(plans,None,90,rank=True),plans)

    def test_dated_departure_evidence_takes_precedence_over_history(self):
        for status in ("at_origin","confirmed_departure","seen_in_service"):
            a=plan()
            a["legs"][0]["origin_departure"]={"status":status}
            self.assertNotIn("transfer_risk",evaluate({},a)[0])

    def test_comparison_shows_typical_lateness_of_direct_alternative(self):
        a,b=plan(),plan((3,),(20,),())
        records={(1,11):days(*([500]*6)),(2,12):days(*([555]*6)),(3,11):days(*([515]*6))}
        self.assertIs(evaluate(records,a,b)[0],b)
        self.assertEqual(b["risk_comparison"]["median_delay_seconds"],930)

    def test_sparse_history_and_dated_calls_do_not_become_certainty(self):
        a=plan()
        a["legs"][-1]["calls"]=[{"source":"live_inferred"}]
        self.assertNotIn("transfer_risk",evaluate({},a)[0])
