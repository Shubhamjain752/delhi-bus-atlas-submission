"""Small synthetic checks for the retrospective comparison."""
from datetime import datetime
import unittest

from tools.december_panel import paired, score_one, validate, walking
from tools.freeze_december_panel import atlas_plan, raftaar_plan
from tools.score_heldout_journeys import Visit
from tools.verify_december_panel import check


WHEN = datetime.fromisoformat("2026-10-25T08:00:00+05:30")
T = int(WHEN.timestamp())
CASE = dict(id="a", sample="fresh", depart=WHEN.isoformat(), origin="28,77", destination="28,78")
STOP = lambda i: dict(id=str(i), name=str(i))


def bus(r, a, b):
    return dict(mode="bus", route=str(r), route_id=str(r), **{"from": STOP(a)}, to=STOP(b),
                departure=WHEN.isoformat(), arrival=WHEN.isoformat(), seconds=0, source="timetable")


def walk(s):
    return dict(mode="walk", seconds=s, distance_m=s, source="OpenStreetMap pedestrian network")


def example():
    return dict(legs=[walk(4), bus(10, 1, 2), walk(35), bus(20, 3, 4), bus(30, 4, 5), walk(7)],
                arrival=WHEN.isoformat(), access_walk_seconds=4, transfer_walk_seconds=35,
                egress_walk_seconds=7, walk_seconds=46, duration_seconds=46, wait_seconds=0, ride_seconds=0)


def fixture():
    return {(r, s): [Visit(r, T+lo, T+hi, 0)] for r, s, lo, hi in
            [(10,1,5,6),(10,2,10,12),(20,3,138,140),(20,4,150,151),
             (30,4,242,243),(30,5,260,261),(31,4,240,241),(31,6,250,251)]}


class Replay(unittest.TestCase):
    def score(self, plan, visits=None):
        return score_one(CASE, "current", atlas_plan(plan, WHEN), fixture() if visits is None else visits,
                         T+14400, lambda *args: "eligible")

    def test_one_walk_per_connection_including_zero(self):
        result = self.score(example())
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["finish_hi"], 268)
        self.assertEqual(result["transfer_walks"], "[35,0]")
        shifted = fixture()
        shifted[20,3] = [Visit(20,T+135,T+136,0)]
        self.assertNotEqual(self.score(example(), shifted)["status"], "complete")

    def test_exit_switches_line_platform_and_walk_together(self):
        j = example()
        j["legs"][4]["boarding_routes"] = [dict(route_id="30")]
        alt = example()
        alt["legs"][4] = bus(31,4,6)
        alt["legs"][4]["boarding_routes"] = [dict(route_id="31")]
        alt["legs"][-1] = walk(42)
        alt.update(egress_walk_seconds=42, duration_seconds=81, walk_seconds=81)
        j["boarding_options"] = [alt]
        seen = fixture()
        seen[31,4] = [Visit(31,T+241,T+241,0)]
        result = self.score(j, seen)
        self.assertEqual(result["finish_hi"],293)
        self.assertEqual(result["used_other_exit"],1)

    def test_connection_deadline_at_every_change(self):
        j = example()
        j["legs"][3]["boarding_routes"] = [dict(route_id="20", board_by_for_connection=WHEN.isoformat())]
        row = self.score(j)
        self.assertEqual(row["status"],"connection_deadline_not_verified")
        self.assertEqual(row["pickup_lo"],5)
        self.assertEqual(row["finish_hi"],"")
        j["legs"][1]["boarding_routes"] = [dict(route_id="10", board_by_for_connection=WHEN.isoformat())]
        self.assertEqual(self.score(j)["pickup_lo"],"")

    def test_missing_exit_never_skips_to_later_vehicle(self):
        obs = fixture()
        obs[10,1].append(Visit(44,T+15,T+16,0))
        obs[10,2] = [Visit(44,T+21,T+22,0)]
        row = self.score(example(), obs)
        self.assertEqual(row["status"],"same_bus_exit_unobserved")
        self.assertEqual(row["pickup_hi"],6)
        self.assertEqual(row["finish_hi"],"")

    def test_native_raftaar_transfer_penalty_is_removed_only_once(self):
        def ride(r, a, b):
            return dict(mode="bus",lines=[dict(route=str(r))],board=STOP(a),alight=STOP(b),wait_min=1,ride_min=3)
        def foot(m):
            return dict(mode="walk",minutes=m,distance_m=10)
        raw=dict(legs=[foot(1),ride(1,1,2),foot(2),ride(2,3,4),ride(3,4,5),foot(0.5)], duration_min=25)
        plan=raftaar_plan(raw,WHEN,dict(zip("123","123")),60)
        self.assertEqual(plan["transfer_walks"],[60,0])
        self.assertEqual(plan["walk_seconds"],150)

    def test_reject_duplicate_or_unpaired_rows(self):
        row=dict(CASE,arm="current")
        with self.assertRaises(ValueError):
            validate([row,row],[CASE],["current"])
        with self.assertRaises(ValueError):
            validate([row],[CASE],["current","previous"])

    def test_walk_uncertainty_is_visible(self):
        j=example()
        self.assertEqual(walking(atlas_plan(j,WHEN)),"mapped")
        j["legs"][2]["inferred_crossing_access_m"]=6
        self.assertEqual(walking(atlas_plan(j,WHEN)),"mapped_with_caution")
        j["legs"][0]["estimated"]=True
        self.assertEqual(walking(atlas_plan(j,WHEN)),"estimated")

    def test_touching_intervals_overlap_and_missing_comparator_is_excluded(self):
        a=dict(finish_error_s=-4,finish_lo=3,finish_hi=7,changes=0)
        b=dict(finish_error_s=12,finish_lo=7,finish_hi=14,changes=1)
        result=paired({"a":a,"b":a},{"a":b,"b":dict(finish_error_s="")},"finish")
        self.assertEqual(result["closer"],[1,0,0])
        self.assertEqual(result["earlier_later_overlap"],[0,0,1])
        self.assertEqual(result["both_direct"],0)

    def test_public_audit_rebuilds_ready_times_and_rejects_an_edited_score(self):
        row = {k:str(v) for k,v in self.score(example()).items()}
        check(row)
        with self.assertRaises(ValueError):
            check(dict(row, finish_error_s="0"))

    def test_partial_observation_does_not_establish_arrival(self):
        row = score_one(CASE, "current", atlas_plan(example(), WHEN), fixture(), T+200,
                        lambda *args: "eligible")
        self.assertEqual(row["pickup_hi"],6)
        self.assertEqual(row["finish_hi"],"")
        self.assertEqual(row["status"],"no_witnessed_pickup_within_horizon")

    def test_ambiguous_branch_is_unscored_even_when_exit_seen(self):
        row = score_one(CASE, "current", atlas_plan(example(), WHEN), fixture(), T+14400,
                        lambda *args: "ambiguous")
        self.assertEqual(row["status"],"first_bus_branch_uncertain")
        self.assertEqual(row["pickup_hi"],"")
        self.assertEqual(row["finish_hi"],"")
