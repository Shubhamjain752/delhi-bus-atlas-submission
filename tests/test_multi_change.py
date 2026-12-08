"""Connections must stay feasible at each platform and across service midnight."""
import tempfile
import unittest
import gzip
import json
from unittest.mock import patch
from datetime import datetime
from pathlib import Path

from test_router import feed
from transit.router import IST, Router
from transit import transfer_index
from transit.preferences import balanced_selection
from tools.freeze_journey_holdout import compact


def chain(data, *, night=False):
    # The two short walks take different times. The third change is at the same pole.
    data["stops"] = data["stops"][:1] + [
        [name, name, 28.6, lon] for name, lon in
        zip("ABCDEFG", [77.20, 77.22, 77.221, 77.24, 77.241, 77.26, 77.28])]
    for key in ("routes", "trips", "stop_times"):
        data[key] = data[key][:1]
    def clock(minutes):
        h,m = divmod(minutes + (23 if night else 8)*60 + (50 if night else 0),60)
        return f"{h:02}:{m:02}:00"
    for route,stops,dep,arr in [("a","AB",0,5), ("b","CD",9,14),
                                ("miss","EF",17,18), ("c","EF",20,25), ("d","FG",27,33)]:
        data["routes"].append([route,route,"DTC"])
        data["trips"].append([route,"s",route,""])
        for i, minutes in enumerate((dep,arr)):
            data["stop_times"].append([route,stops[i],i,clock(minutes),clock(minutes)])


class Walk:
    def route(self, a, b, max_distance_m=None):
        seconds = {(77.22,77.221):100,(77.24,77.241):180}.get((a[1],b[1]))
        if seconds:
            return dict(seconds=seconds, distance_m=110, source="osm", geometry=[a,b])


class MultiChange(unittest.TestCase):
    def test_earliest_matches_exhaustive_search_on_a_small_timetable(self):
        # Independent reference: try every eligible vehicle and every later
        # exit. Include overtaking, a through ride, a missed connection, a
        # slower alternative and a shortcut requiring all four buses.
        services = [
            ("first","ABC",[0,4,11]), ("fast","AB",[2,5]),
            ("late","AC",[14,22]), ("local","BCD",[6,12,18]),
            ("express","BD",[7,10]), ("next","DE",[12,15]),
            ("early","EF",[16,20]), ("last","EF",[17,21]),
            ("through","CF",[14,40]), ("later","DF",[23,35]),
            ("direct","AF",[20,55]),
        ]
        def timetable(data):
            chain(data)
            for key in ("routes","trips","stop_times"):
                data[key] = data[key][:1]
            for line, stops, minutes in services:
                data["routes"].append([line,line,"DTC"])
                data["trips"].append([line,"s",line,""])
                for i,(s,m) in enumerate(zip(stops,minutes)):
                    clock = f"08:{m:02}:00"
                    data["stop_times"].append([line,s,i,clock,clock])
        def enumerate_arrivals(stop, ready, buses):
            if stop == "F":
                yield ready
            elif buses:
                for _, stops, minutes in services:
                    if stop not in stops:
                        continue
                    i = stops.index(stop)
                    if minutes[i]*60 < ready + (0 if stop=="A" else 90):
                        continue
                    for j in range(i+1,len(stops)):
                        yield from enumerate_arrivals(stops[j], minutes[j]*60, buses-1)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            feed(folder/"t.zip", timetable)
            r = Router(folder/"t.zip", folder, None, None)
            for minute in (0,1,3,14,21):
                when = datetime(2026,10,15,8,minute,tzinfo=IST)
                for limit in range(4):
                    with self.subTest(minute=minute, limit=limit):
                        best = min(enumerate_arrivals("A",minute*60,limit+1),default=None)
                        plans = r.journeys("A","F",when,max_transfers=limit,max_walk_m=0,
                                           transfer_walk_m=0)["journeys"]
                        got = plans[0]["duration_seconds"]+minute*60 if plans else None
                        self.assertEqual(got,best)

    def make(self, night=False, walking=True):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        feed(folder/"t.zip", lambda d: chain(d,night=night))
        return Router(folder/"t.zip", folder, Walk() if walking else None, None)

    def test_three_changes_charge_every_walk_and_reject_too_early_bus(self):
        r = self.make()
        when = datetime(2026,10,15,7,59,tzinfo=IST)
        self.assertFalse(r.journeys("A","G",when,max_transfers=2)["journeys"])
        j = r.journeys("A","G",when)["journeys"][0]
        self.assertEqual(j["transfers"],3)
        self.assertEqual([l["route"] for l in j["legs"] if l["mode"]=="bus"],list("abcd"))
        self.assertEqual(j["transfer_walk_seconds"],280)
        self.assertEqual(j["duration_seconds"],34*60)
        self.assertEqual(sum(l["seconds"] for l in j["legs"]),34*60)
        self.assertEqual(compact(j)["transfer_walks"],[100,180,0])
        self.assertFalse(r.journeys("A","G",when,transfer_buffer_seconds=181)["journeys"])

    def test_two_changes_and_previous_service_day(self):
        r = self.make(night=True)
        when = datetime(2026,10,15,23,49,tzinfo=IST)
        self.assertFalse(r.journeys("A","F",when,max_transfers=1)["journeys"])
        j = r.journeys("A","F",when,max_transfers=2)["journeys"][0]
        self.assertEqual(j["arrival"],"2026-10-16T00:15:00+05:30")
        self.assertEqual(j["transfers"],2)

    def test_cannot_jump_an_unmapped_walk_or_exceed_walk_limit(self):
        when = datetime(2026,10,15,7,59,tzinfo=IST)
        self.assertFalse(self.make(walking=False).journeys("A","G",when)["journeys"])
        self.assertFalse(self.make().journeys("A","G",when,transfer_walk_m=50)["journeys"])

    def test_unmapped_walk_is_automatic_can_be_disabled_and_has_no_directions(self):
        r = self.make()
        when = datetime(2026,10,15,7,59,tzinfo=IST)
        def estimate(a, b, max_distance_m):
            if (a[1], b[1]) == (77.24,77.241):
                return dict(seconds=180, distance_m=150, estimated=True, warning="Check the path",
                            geometry=[], source="Straight-line distance estimate")
        old = r.walking.route
        r.walking.gap_estimate = estimate
        r.walking.route = lambda a,b,max_distance_m=None: None if estimate(a,b,max_distance_m) else old(a,b)
        self.assertFalse(r.journeys("A","G",when,allow_estimated_walks=False)["journeys"])
        plan = r.journeys("A","G",when)
        guessed, = (leg for leg in plan["journeys"][0]["legs"] if leg.get("estimated"))
        self.assertEqual(guessed["geometry"], [])
        self.assertEqual(guessed["warning"], "Check the path")
        self.assertTrue(plan["warnings"])
        self.assertFalse(r.journeys("A","G",when,allow_estimated_walks=False)["journeys"])

    def test_index_matches_dynamic_search_and_ignores_changed_map(self):
        r = self.make()
        when = datetime(2026,10,15,7,59,tzinfo=IST)
        original = r.journeys("A","G",when)["journeys"]
        r.walking.data_dir = r.cache_path.parent
        r.walking.use_crossing_access = True
        r.walking.gap_estimate = lambda *a, **kw: None
        packed = transfer_index.build(r)
        self.assertTrue(json.loads(gzip.decompress(packed))["platforms"]["B"])
        (r.walking.data_dir / transfer_index.NAME).write_bytes(packed)
        r.transfer_index = transfer_index.load(r)
        self.assertTrue(r.transfer_index)
        r.change_links.clear()
        self.assertEqual(r.journeys("A","G",when)["journeys"], original)
        r.walking.use_crossing_access = False
        self.assertEqual(transfer_index.load(r), {})

    def test_a_cancelled_middle_bus_cannot_complete_a_chain(self):
        from transit.router import _Query
        r = self.make()
        when = datetime(2026,10,15,7,59,tzinfo=IST)
        original = _Query.next_rides
        def cancelled(q, pid, i, ready, **kw):
            if q.r.patterns[pid].route == "c":
                return []
            return original(q, pid, i, ready, **kw)
        with patch.object(_Query,"next_rides",cancelled):
            self.assertFalse(r.journeys("A","G",when)["journeys"])

    def test_prefer_simpler_trip_for_small_gain_but_keep_faster_choice(self):
        order, _ = balanced_selection([(990,100,3),(1000,100,1)], 3)
        self.assertEqual(order,[1,0])
        order, _ = balanced_selection([(900,100,3),(1000,100,1)], 3)
        self.assertEqual(order[0],0)

    def test_useful_alternative_precedes_extra_changes_and_labels_follow_the_move(self):
        from transit.preferences import show_alternatives
        def trip(lines, time, walk):
            return dict(duration_seconds=time,walk_seconds=walk,transfers=len(lines)-1,
                        legs=[dict(mode="bus",route=r) for r in lines])
        a=trip("abc",2648,336)
        b=trip("abcd",2694,336)
        c=trip("abcd",2704,336)
        d=trip("ac",2722,369)
        e=trip("x",5200,50)
        plans=[a,b,c,d,e]
        policy=dict(primary_count=3,faster_index=1,less_walking_index=3)
        show_alternatives(plans,policy)
        self.assertEqual(plans,[a,d,b,c,e])
        self.assertEqual(policy,dict(primary_count=3,faster_index=2,less_walking_index=1))
        # Keep a genuinely faster alternative and a shorter walk. Keep first
        # even when one of the other choices beats it on every measure.
        f=trip("pq",2500,320)
        g=trip("ab",2700,100)
        plans=[a,b,c,f,g]
        show_alternatives(plans,{})
        self.assertEqual(plans,[a,f,g,b,c])
        plans=[a,b,c,d,e]
        show_alternatives(plans,None)
        self.assertEqual(plans,[a,b,c,d,e])

    def test_platform_only_example_never_claims_a_walk_or_full_arrival(self):
        r = self.make()
        when = datetime(2026,10,15,7,44,tzinfo=IST)
        result = r.journeys("28.601,77.20","28.601,77.28",when)
        self.assertFalse(result["journeys"])
        option = r.between_nearby_stops(result["origin"], result["destination"], when)
        self.assertEqual(option["ready_at"], "2026-10-15T07:59:00+05:30")
        self.assertGreater(option["origin_gap_m"], 100)
        self.assertGreater(option["destination_gap_m"], 100)
        self.assertEqual([l["route"] for l in option["legs"] if l["mode"]=="bus"], list("abcd"))
        self.assertEqual([l["seconds"] for l in option["legs"] if l["mode"]=="walk"],[100,180])
        self.assertEqual(option["legs"][0]["mode"], "bus")
        self.assertEqual(option["legs"][-1]["mode"], "bus")
        self.assertNotIn("arrival",option)
        self.assertIsNone(r.between_nearby_stops(result["origin"], result["destination"], when,
                                                max_transfers=1))

    def test_stop_only_retry_respects_a_smaller_limit_and_keeps_the_original_clock(self):
        r = self.make()
        when = datetime(2026,10,15,7,39,tzinfo=IST)
        result = r.journeys("28.609,77.20","28.609,77.28",when)
        self.assertFalse(result["journeys"])
        args = result["origin"],result["destination"],when
        self.assertIsNone(r.between_nearby_stops(*args,max_walk_m=950))
        self.assertIsNone(r.between_nearby_stops(*args,horizon_seconds=45*60))
        option = r.between_nearby_stops(*args)
        self.assertEqual(option["ready_at"],"2026-10-15T07:59:00+05:30")
        self.assertGreater(option["origin_gap_m"],950)
        self.assertNotIn("arrival",option)

    def test_history_carries_each_walk_and_arrival_into_the_next_pickup(self):
        from test_boarding_history import history
        def numbered(data):
            chain(data)
            ids = dict(zip("ABCDEFG","1234567"))
            routes = dict(zip(("a","b","miss","c","d"),"12345"))
            for row in data["stops"][1:]:
                row[0] = ids[row[0]]
            for row in data["stop_times"][1:]:
                row[1] = ids[row[1]]
            for table in ("routes","trips"):
                for row in data[table][1:]:
                    row[0] = routes[row[0]]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            feed(folder/"t.zip", numbered)
            r = Router(folder/"t.zip", folder, Walk(), None)
            # The first report for each onward line is too early after the
            # previous ride and its particular walk. All pickups share a day.
            series = {(1,1):[480],(2,3):[487,489],(4,5):[497,500],(5,6):[506,508]}
            r.boarding_history = history({key:{d:times for d in range(31)}
                                          for key,times in series.items()})
            when = datetime(2026,10,26,7,59,tzinfo=IST)
            j = r.journeys("1","7",when)["journeys"][0]
            buses = [l for l in j["legs"] if l["mode"]=="bus"]
            self.assertEqual([l["departure"][11:19] for l in buses],
                             ["08:00:30","08:09:30","08:20:30","08:28:30"])
            self.assertTrue(all("boarding_estimate" in l for l in buses))
            self.assertEqual(j["arrival"][11:19],"08:34:30")
            self.assertEqual(sum(l["seconds"] for l in j["legs"]),j["duration_seconds"])
