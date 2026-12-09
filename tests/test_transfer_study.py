"""Checks that the public transfer report keeps the same trips and missing evidence."""
import unittest
from datetime import datetime
import json

from tools.transfer_risk_study import ARMS, DOC, calibration, cases, forecasts, paired, read
from tools.transfer_waits import first_wait, late_change


class TransferStudyTest(unittest.TestCase):
    def test_pickup_diagnosis_uses_both_bounds_walk_and_allowance(self):
        plan = dict(legs=[dict(departure="2026-10-26T23:55:00+05:30",
                               arrival="2026-10-27T00:05:00+05:30"),
                          dict(departure="2026-10-27T00:10:00+05:30")], transfer_walks=[30])

        def reason(lo, hi):
            row = dict(depart="2026-10-26T23:50:00+05:30", pickup_lo_s=lo, pickup_hi_s=hi)
            return late_change(row, plan)

        self.assertEqual(reason("481", "500"), "pickup alone too late")
        self.assertEqual(reason("470", "480"), "needed longer ride to explain miss")
        self.assertEqual(reason("480", "481"), "pickup interval straddles cutoff")
        self.assertEqual(reason("", ""), "unknown pickup")

    def test_next_bus_wait_preserves_uncertainty(self):
        trace = [dict(alight_lower=100, alight_upper=110), dict(board_lower=270, board_upper=280)]
        self.assertEqual(first_wait(trace, "same_bus_exit_unobserved", 60), (10, 30))
        self.assertIsNone(first_wait(trace, "first_bus_branch_uncertain", 60))
        self.assertIsNone(first_wait(trace[:1], "same_bus_exit_unobserved", 60))
        self.assertIsNone(first_wait(trace, "connection_deadline_not_verified", 60))
        self.assertEqual(first_wait(trace + [{}], "first_bus_order_uncertain", 60), (10, 30))
        with self.assertRaises(ValueError):
            first_wait(trace, "complete", 90)

    def test_second_bus_comparison_keeps_every_transfer_request(self):
        rows = read(DOC / "transfer-waits.csv")
        results = {(r["id"],r["planner"]):r for r in read(DOC / "transfer-results.csv")
                   if int(r["changes"] or 0) > 0}
        self.assertCountEqual([(r["id"], r["planner"]) for r in rows], results.keys())
        for r in rows:
            original = results[r["id"], r["planner"]]
            self.assertEqual(r["status"], original["observed"])
            self.assertEqual(bool(r["wait_low_s"]), bool(r["wait_high_s"]))
            if r["wait_low_s"]:
                self.assertTrue(0 <= float(r["wait_low_s"]) <= float(r["wait_high_s"]))
                self.assertTrue(json.loads(original["ready_intervals_s"]))

    def test_missing_passages_and_borderline_deadlines_are_not_misses(self):
        rows=[dict(found="1",changes="1",change_deadlines=k,probability=p)
              for k,p in [("in_time",.75),("late",.25),("uncertain",.99),("",.8),("late","")]]
        self.assertEqual(calibration(rows),dict(n=2,predicted=.5,observed=.5,
                                                brier=.0625,always_in_time=.5))

    def test_same_search_denominator_and_absolute_errors(self):
        rows={1:{"a":{"s":"-120"},"b":{"s":"60"}},
              2:{"a":{"s":"0"},"b":{"s":""}},
              3:{"a":{"s":"60"},"b":{"s":"-60"}}}
        result=paired(rows,("a","b"),"s")
        self.assertEqual(result["n"],2)
        self.assertEqual(result["mae_minutes"],dict(a=1.5,b=1.0))
        self.assertEqual(result["first_closer_tied_second_closer"],[0,1,1])

    def test_frozen_predictions_and_scored_rows(self):
        for diagnostic in (True,False):
            requests=cases(diagnostic)
            self.assertEqual(len(requests),4 if diagnostic else 168)
            prefix="transfer-rechecks" if diagnostic else "transfer-forecasts"
            saved=forecasts(DOC/(prefix+".jsonl.gz"),requests)
            rows=read(DOC/("transfer-rechecks.csv" if diagnostic else "transfer-results.csv"))
            self.assertEqual([(r["id"],r["planner"]) for r in rows],
                             [(c["id"],a) for c in requests for a in ARMS])
            for r in rows:
                plan,card=saved[r["id"],r["planner"]]
                self.assertEqual(bool(int(r["found"])),bool(plan))
                if not plan:
                    self.assertFalse(r["pickup_error_s"] or r["finish_error_s"])
                    continue
                self.assertEqual(r["buses"]," / ".join(l["route"] for l in plan["legs"]))
                if r["pickup_error_s"]:
                    mid=(float(r["pickup_lo_s"])+float(r["pickup_hi_s"]))/2
                    self.assertAlmostEqual(abs(float(r["pickup_error_s"])),
                                           abs(float(r["planned_pickup_s"])-mid),delta=1)
                if r["finish_error_s"]:
                    mid=(float(r["finish_lo_s"])+float(r["finish_hi_s"]))/2
                    duration=(datetime.fromisoformat(r["predicted_arrival"])-
                              datetime.fromisoformat(r["depart"])).total_seconds()
                    self.assertAlmostEqual(abs(float(r["finish_error_s"])),abs(duration-mid),delta=1)
                if r["planner"] in ("new","old"):
                    self.assertEqual(int(r["switched"]),card["switched"])
                    for estimate in card["risk"]:
                        yes=estimate["on_time_days"]
                        n=estimate["checked_days"]
                        total=estimate["eligible_days"]
                        self.assertTrue(0<=yes<=n<=total)
                        self.assertLessEqual(estimate["recovery_days"],n-yes)
                        expected=round(yes/n,4) if n>=4 and 2*n>=total else None
                        self.assertEqual(estimate["probability"],expected)
                    if card["risk"]:
                        p=card["risk"][0]["probability"]
                        self.assertEqual(float(r["probability"]) if r["probability"] else None,p)
                    intervals=json.loads(r["ready_intervals_s"] or "[]")
                    for k,outcome in enumerate(r["change_deadlines"].split()):
                        when=datetime.fromisoformat(r["onward_departures"].split()[k])
                        due=(when-datetime.fromisoformat(r["depart"])).total_seconds()
                        low,high=intervals[k]
                        self.assertEqual(outcome,"in_time" if high<=due else "late" if low>due else "uncertain")
