from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_router import feed
from transit.router import IST, Router, _Query
from transit.endpoints import nearby_alighting_option, plan_with_stop_names, suggestions


def extra_platforms(data):
    data["stops"].extend([["Q", "Clock Tower", 28.6002, 77.24], ["F", "Clock Tower", 28.65, 77.24]])
    # Q serves more routes than platform C, but only as their first stop.
    for i in range(5):
        route = f"q{i}"
        data["routes"].append([route, route, "DTC"])
        data["trips"].append([route, "s", route, ""])
        data["stop_times"].extend([[route, "Q", 0, "08:00:00", "08:00:00"],
                                   [route, "A", 1, "08:12:00", "08:12:00"]])


class StopNamesTest(unittest.TestCase):
    def test_unmapped_last_walk_can_be_shown_beside_a_complete_route(self):
        def timetable(st):
            st["stops"].append(["D","Other side",28.6009,77.24])
            st["trips"].append(["r1","s","direct",""])
            st["stop_times"].extend([["direct","A",0,"08:01:00","08:01:00"],
                                     ["direct","D",1,"08:15:00","08:15:00"]])
        folder = self.folder
        feed(folder/"other.zip",timetable)
        router = Router(folder/"other.zip",folder,None,None)
        result = router.journeys("A","C",self.at)
        self.assertTrue(all(j["legs"][-1]["to"]["id"]=="C" for j in result["journeys"]))
        partial = result["nearby_alighting_option"]
        self.assertEqual(partial["journey"]["legs"][-1]["to"]["id"],"D")
        self.assertEqual(partial["final_walk_budget_seconds"],480)
        self.assertAlmostEqual(partial["straight_line_distance_m"],100,delta=1)
        self.assertNotIn("estimated_walk",partial)
        restricted = router.journeys("A","C",self.at,max_walk_m=50)
        self.assertNotIn("nearby_alighting_option",restricted)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.folder = Path(temp.name)
        self.addCleanup(temp.cleanup)
        root = self.folder
        feed(root / "feed.zip", extra_platforms)
        (root / "metro-entrances.json").write_text(json.dumps([{
            "osm_node": 123, "name": "Clock Tower Metro Gate 7", "street": "Market Road",
            "aliases": ["Clock Tower Gate 7", "Clock Tower"], "lat": 28.6002, "lon": 77.24
        }]), encoding="utf-8")
        self.router = Router(root / "feed.zip", root, None, None)
        self.at = datetime(2026, 10, 15, 7, 57, tzinfo=IST)

    def test_station_and_street_entrance_are_distinct_picker_choices(self):
        places = suggestions(self.router, "Clock Tower", 10, include_entrances=True)
        self.assertEqual(places[0]["id"], "Q")
        entrance = next(point for point in places if point.get("entrance_id"))
        self.assertIsNone(entrance["id"])
        self.assertEqual(entrance["street"], "Market Road")
        self.assertFalse(any(point.get("entrance_id") for point in suggestions(self.router, "Clock Tower", 10)))
        self.assertEqual(suggestions(self.router, "Clock Tower Gate 7", 1, include_entrances=True), [entrance])
        self.assertEqual(self.router._place("Clock Tower")["id"], "Q")
        self.assertEqual(self.router._place("Q")["id"], "Q")
        self.assertEqual(self.router._place("28.6002,77.24")["name"], "28.60020, 77.24000")
        for value in (entrance["name"], "Clock Tower Gate 7", entrance["entrance_id"]):
            with self.subTest(value=value):
                for origin, destination, side in (("A",value,"destination"),(value,"A","origin")):
                    place = plan_with_stop_names(self.router, origin, destination, self.at)[side]
                    self.assertEqual((place["name"], place["id"], place["lat"], place["lon"]),
                                     (entrance["name"], None, 28.6002, 77.24))


    def test_free_text_keeps_a_served_same_name_platform(self):
        self.assertEqual(self.router.search("clock tower")[0]["id"], "Q")
        result = plan_with_stop_names(self.router, "A", "Clock Tower", self.at)
        self.assertTrue(result["journeys"])
        self.assertEqual(result["destination"]["id"], "C")
        self.assertTrue(any("stop C." in warning for warning in result["warnings"]))
        self.assertEqual(suggestions(self.router, "Q", 1)[0]["via_stop"], "Alpha")
        self.assertNotIn("via_stop", self.router.stops["Q"])

    def test_exact_platform_or_pin_stays_fixed_and_shows_partial_ride(self):
        for destination in ("Q", "28.6002,77.24"):
            with self.subTest(destination=destination):
                result = plan_with_stop_names(self.router, "A", destination, self.at)
                self.assertEqual(result["journeys"], [])
                option = nearby_alighting_option(self.router, result, self.at)
                self.assertEqual(option["destination"], result["destination"])
                self.assertEqual(option["alighting_stop"]["id"], "C")
                self.assertEqual(option["journey"]["legs"][-1]["mode"], "bus")
                self.assertEqual(option["journey"]["legs"][-1]["arrival"], option["journey"]["arrival"])
                self.assertAlmostEqual(option["straight_line_distance_m"], 22, delta=1)
                self.assertNotIn("estimated_walk", option)
        far = plan_with_stop_names(self.router, "A", "F", self.at)
        self.assertFalse(far["journeys"])
        self.assertIsNone(nearby_alighting_option(self.router, far, self.at))

    def test_rounded_platform_coordinates_work_at_both_ends(self):
        # Coordinates entered through the public map have five decimal places.
        # This feed fixture has no pedestrian network, like a disconnected stop.
        self.router.stops["A"].update(lat=28.6000043, lon=77.2000032)
        self.router.stops["C"].update(lat=28.60000043, lon=77.24000032)
        result = plan_with_stop_names(self.router, "28.60000,77.20000", "28.600000,77.240000",
                                      self.at, max_walk_m=0)
        pinned = plan_with_stop_names(self.router, "A", "C", self.at)
        self.assertTrue(result["journeys"])
        self.assertEqual(result["journeys"][0]["arrival"], pinned["journeys"][0]["arrival"])
        self.assertEqual(result["journeys"][0]["access_walk_seconds"], 0)
        self.assertEqual(result["journeys"][0]["egress_walk_seconds"], 0)
        self.assertIsNone(result["origin"]["id"])
        self.assertIsNone(result["destination"]["id"])
        # A close but independently placed pin still needs a walking path.
        self.assertFalse(plan_with_stop_names(self.router, "28.600003,77.200002", "C", self.at)["journeys"])

    def test_a_pin_cannot_choose_between_colocated_platforms(self):
        self.router.stops["Q"].update(lat=28.6, lon=77.24)
        self.assertFalse(plan_with_stop_names(self.router, "A", "28.6,77.24", self.at)["journeys"])
        self.assertTrue(plan_with_stop_names(self.router, "A", "C", self.at)["journeys"])

    def test_farther_platform_is_compared_even_when_a_nearer_bus_runs(self):
        def extra(data):
            data["stops"].append(["D", "Express stop", 28.6, 77.212])
            data["trips"].append(["r2", "s", "express", ""])
            data["stop_times"].extend([["express","D",0,"08:18:00","08:18:00"],
                                       ["express","C",1,"08:20:00","08:20:00"]])

        class Paths:
            def route(self, start, end, *, max_distance_m=None):
                if start == (28.6,77.2) and end == (28.6,77.212) and max_distance_m >= 1200:
                    return dict(seconds=960, distance_m=1200, geometry=[start,end], source="walking_graph")

        feed(self.folder/"express.zip", extra)
        router = Router(self.folder/"express.zip", self.folder, Paths(), None)
        at = self.at.replace(hour=7, minute=59, second=0)
        for preference in ("balanced", "earliest"):
            def search(**options):
                return plan_with_stop_names(router, "A", "C", at, preference=preference, **options)["journeys"]
            self.assertEqual(search(max_walk_m=1100)[0]["arrival"][11:16], "08:23")
            self.assertEqual(search()[0]["arrival"][11:16], "08:20")
            self.assertEqual(search(limit=1)[0]["access_walk_seconds"], 960)

    def test_longer_approach_uses_a_mapped_walk_and_respects_the_explicit_limit(self):
        origin = (28.6, 77.186)
        class MappedApproach:
            def route(self, start, end, *, max_distance_m=None):
                if start == origin and end == (28.6, 77.2) and max_distance_m >= 1400:
                    return {"seconds":1120, "distance_m":1400, "geometry":[list(start), list(end)], "source":"walking_graph"}

        self.router.walking = MappedApproach()
        depart = self.at.replace(minute=30)
        explicit = plan_with_stop_names(self.router, origin, "B", depart, preference="balanced", max_walk_m=1100)
        self.assertFalse(explicit["journeys"])
        recovered = plan_with_stop_names(self.router, origin, "B", depart, preference="balanced")
        self.assertEqual(recovered["journeys"][0]["access_walk_seconds"], 1120)
        self.assertEqual(recovered["limits"]["max_walk_m"], 1600)
        self.assertIn("longer walk", recovered["warnings"][0])
        self.assertTrue(plan_with_stop_names(self.router, origin, "B", depart, preference="earliest")["journeys"])
        with patch.object(self.router, "journeys", wraps=self.router.journeys) as searches:
            normal = plan_with_stop_names(self.router, "A", "B", depart, preference="balanced")
        self.assertTrue(normal["journeys"])
        self.assertEqual(searches.call_count, 1)
        self.router.walking = None
        blocked = plan_with_stop_names(self.router, origin, "B", depart, preference="balanced")
        self.assertFalse(blocked["journeys"])
        self.assertEqual(blocked["limits"]["max_walk_m"], 1600)

    def test_inaccessible_stops_do_not_use_up_transfer_search_places(self):
        query = _Query(self.router, self.at, {})
        for i in range(15):
            key = f"S{i}"
            self.router.stops[key] = {"id": key, "name": key, "lat": 28.6001, "lon": 77.20}
        self.router._nearby = lambda point, radius: [(i, f"S{i}") for i in range(15)]
        def walk(a, b, *, limit):
            self.assertEqual(limit, query.max_walk)
            return {"seconds": 25, "distance_m": 30} if b["id"] == "S14" else None
        query.walk = walk
        self.assertIn("S14", query.endpoint(self.router.stops["A"], True))
