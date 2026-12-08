import json
import unittest

from tools.connection_study import compare, compact_card, misses_planned_change, opportunities, ready_intervals, record, seconds


class EvidenceTests(unittest.TestCase):
    start = "2026-10-25T23:55:00+05:30"
    onward = "2026-10-26T00:10:00+05:30"
    plan = dict(legs=[{},dict(departure=onward)],transfer_walks=[60])

    def observed(self,lo,hi):
        end = seconds(self.onward)-150
        return dict(trace=json.dumps([dict(alight_lower=end+lo,alight_upper=end+hi)]))

    def test_both_ends_of_interval_include_walk_and_change_allowance(self):
        for a,b,status in [(-30,0,"in_time"),(1,20,"late"),(-1,1,"uncertain")]:
            seen = self.observed(a,b)
            self.assertEqual(list(opportunities(self.plan,seen)),[status])
            self.assertEqual(json.loads(ready_intervals(dict(depart=self.start),self.plan,seen)),[[900+a,900+b]])

    def test_unseen_exit_or_no_printed_deadline_cannot_confirm_a_miss(self):
        self.assertEqual(list(opportunities(self.plan,dict(trace="[{}]"))),[])
        self.assertEqual(list(opportunities(dict(legs=[{},{}],transfer_walks=[10]),self.observed(2,10))),[])

    def test_no_journey_stays_in_coverage_with_blank_errors(self):
        row = record(dict(id="x",depart=self.start),"new",None,{}, {},seconds(self.onward),None)
        self.assertEqual(row["found"],0)
        self.assertEqual(row["pickup_error_s"],"")
        self.assertEqual(row["finish_error_s"],"")

    def test_compare_matches_requests_and_retains_zero_and_ties(self):
        def rows(**errors):
            return {k:dict(error=v) for k,v in errors.items()}
        a=rows(x=-60,y=0,z=120,missing=1,only_a=500)
        b=rows(z=-60,x=60,y=-60,missing="",only_b=900)
        self.assertEqual(compare(a,b,"error"),(3,1.0,1.0,1,1,1))

    def test_prediction_conflict_is_distinct_from_observed_delay(self):
        first=dict(departure=self.start,arrival="2026-10-26T00:05:00+05:30")
        plan=dict(legs=[first,dict(departure=self.onward)],transfer_walks=[60])
        self.assertEqual(misses_planned_change(plan,None),"")
        self.assertEqual(misses_planned_change(plan,"2026-10-25T23:57:30+05:30"),0)
        self.assertEqual(misses_planned_change(plan,"2026-10-25T23:57:31+05:30"),1)

    def test_archive_keeps_warning_and_clock_without_vehicle_details(self):
        card=compact_card(dict(legs=[dict(mode="walk",estimated=True,possible_barrier=True),
                                    dict(mode="bus",vehicle="private",first_bus_forecast=dict(at=self.start))]))
        self.assertTrue(card["legs"][0]["possible_barrier"])
        self.assertEqual(card["legs"][1],dict(mode="bus",first_bus_forecast=dict(at=self.start)))
