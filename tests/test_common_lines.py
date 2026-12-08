import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime
import numpy as np

from test_boarding_history import history
from test_router import feed
from transit.router import Router, IST
from transit.common_lines import choose_lines, prefer_supported, pickup_outlook, first_bus_forecast


class CommonLinesTest(unittest.TestCase):
    def test_overnight_service_gap_survives_the_short_window(self):
        h = history({(1,11): {i:[270] for i in range(6)}})
        ready = 38*60
        days = np.arange(6)
        self.assertIsNone(pickup_outlook(h, days, 6, "11", ("1",), ready))
        late = first_bus_forecast(h, days, 6, "11", ("1",), ready)
        self.assertEqual(late["wait_seconds"], (270-38)*60+30)
        self.assertEqual(late["window_seconds"], 28800)
        self.assertEqual(late["days"], 6)
        self.assertIsNone(first_bus_forecast(h, days, 6, "11", ("2",), ready))

    def test_first_bus_clock_preserves_short_estimate_and_requires_enough_days(self):
        h = history({(1,11): {0:[270],1:[270],2:[270]}})
        d = np.arange(9)
        sparse = first_bus_forecast(h, d, 9, "11", ("1",), 30*60)
        self.assertEqual((sparse["sighted_days"], sparse["days"]), (3, 9))
        self.assertIsNone(first_bus_forecast(h, d[1:], 9, "11", ("1",), 30*60))
        short = pickup_outlook(h,d[:3],9,"11",("1",),260*60)
        v = first_bus_forecast(h,d[:3],9,"11",("1",),260*60)
        self.assertEqual(v["wait_seconds"],short["median_wait_s"])
        self.assertEqual(v["window_seconds"],28800)

    def test_next_night_never_becomes_a_morning_prediction(self):
        h = history({(1,11): {i:[23*60] for i in range(6)}})
        self.assertIsNone(first_bus_forecast(h,np.arange(6),6,"11",("1",),3600))

    def test_wait_profile_keeps_missing_days_and_uses_only_earlier_dates(self):
        h=history({(1,11):{0:[500],1:[500],2:[500],4:[480]}})
        v=pickup_outlook(h, np.arange(5), 4, "11", ("1",), 480*60)
        self.assertEqual(v["days"],4)
        self.assertEqual(v["within_hour_pct"],75)
        self.assertGreater(v["median_wait_s"],20*60)
        self.assertAlmostEqual(v["first_hour_wait_s"],(3*1230+3600)/4,delta=1)
        self.assertIsNone(pickup_outlook(h, np.arange(4),4,"11",("2",),480*60))

    def test_a_sparse_record_cannot_turn_an_hour_into_a_promised_departure(self):
        h=history({(1,11):{0:[500]}})
        v=pickup_outlook(h,np.arange(4),4,"11",("1",),480*60)
        self.assertIsNone(v["median_wait_s"])
        self.assertEqual(v["within_hour_pct"],25)
        self.assertEqual(v["days"],4)

    def test_midnight_profile_does_not_use_a_truncated_last_training_night(self):
        h=history({(1,11):{1:[4],2:[4],3:[4]}})
        v=pickup_outlook(h,np.arange(4),4,"11",("1",),23*3600+55*60)
        self.assertEqual(v["days"],3)
        self.assertEqual(v["within_hour_pct"],100)
        self.assertLess(v["median_wait_s"],1200)

    def test_sparse_examples_never_become_an_unconditional_pickup(self):
        h = history({(1,11): {0:[540], 1:[540], 2:[540]}})
        v = pickup_outlook(h, np.arange(8), 8, "11", ("1",), 480*60)
        self.assertIsNone(v["median_wait_s"])
        self.assertEqual((v["sighted_days"], v["sighted_checks"]), (3, 33))
        self.assertEqual(v["observed_wait_s"], 3630)
        # Repeated checks on just two dates cannot supply the example.
        v = pickup_outlook(h, np.arange(1,8), 8, "11", ("1",), 480*60)
        self.assertIsNone(v["observed_wait_s"])

    def test_partial_route_is_offered_only_with_a_destination_check(self):
        def branches(st):
            st["routes"].append(["third", "3", "DTC"])
            for name, end in [("through", "B"), ("turns", "C")]:
                st["trips"].append(["third", "s", name, ""])
                st["stop_times"].extend([[name,"A",0,"08:04:00","08:04:00"],
                                         [name,end,1,"08:14:00","08:14:00"]])
        with TemporaryDirectory() as folder:
            path = Path(folder)/"test.zip"
            feed(path, branches)
            router = Router(path, path.parent, None, None)
            router.boarding_history = history({})
            result = router.journeys("A","B",datetime(2026,10,26,7,57,tzinfo=IST))
            leg = next(l for j in result["journeys"] for l in j["legs"]
                       if l["mode"]=="bus" and l["route_id"]=="r1")
            self.assertNotIn("third", [x["route_id"] for x in leg.get("boarding_routes",[])])
            alternatives = leg["check_destination_routes"]
            self.assertEqual([x["route_id"] for x in alternatives], ["third"])
            self.assertEqual(alternatives[0]["exit_stop_id"], "B")
            self.assertEqual(alternatives[0]["towards"], router.stops["B"]["name"])

    def test_extra_ride_can_pay_for_itself_when_the_faster_line_is_rare(self):
        # At the same platform, B takes six minutes longer on board. It can
        # still be worth taking because otherwise we usually wait half an hour.
        waits = {"A": [1800]*6, "B": [120]*6, "C": [60]*6}
        self.assertEqual(choose_lines({"A":600,"B":960,"C":1800}, waits), {"A","B"})

    def test_skip_a_long_detour_when_a_fast_bus_is_frequent(self):
        waits = {"fast":[60]*5, "slow":[30]*5}
        self.assertEqual(choose_lines({"fast":600,"slow":1080}, waits), {"fast"})

    def test_bunched_lines_do_not_count_as_two_independent_opportunities(self):
        waits = {"A":[30,1800]*3, "B":[30,1800]*3, "C":[480]*6}
        self.assertIn("C", choose_lines({"A":600,"B":605,"C":900}, waits))

    def test_longer_trip_only_wins_if_a_wait_makes_it_worthwhile(self):
        # (total seconds, predicted wait, walking, comparable history)
        rare=dict(days=6,within_30_pct=10,first_hour_wait_s=1800)
        usual=dict(days=6,within_30_pct=90,first_hour_wait_s=180)
        options=[(2300,120,400,rare),(2950,180,460,usual),(6000,180,300,usual)]
        self.assertEqual(prefer_supported(options),1)
        self.assertEqual(prefer_supported(options[:1]+options[2:]),0)
        self.assertEqual(prefer_supported([(2300,120,400,usual),options[1]]),0)
