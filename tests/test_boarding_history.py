from datetime import date, datetime
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from test_router import feed
from transit.boarding_history import BoardingHistory, NO_BUS, SOURCE
from transit.router import IST, Router


def history(series):
    times, keys, offsets = [], [], [0]
    for (route, stop), days in series.items():
        values = sorted(d * 1440 + minute for d, minutes in days.items() for minute in minutes)
        times.extend(values)
        keys.append((route << 32) + stop)
        offsets.append(len(times))
    meta = {"version":1, "gtfs_sha256":"test", "start":"2026-10-01",
            "split":"2026-10-25", "end":"2026-11-01"}
    return BoardingHistory({"metadata":json.dumps(meta), "minutes":np.asarray(times,dtype="u2"),
                            "keys":keys, "offsets":offsets})


class BoardingHistoryTest(unittest.TestCase):
    def test_chronology_weekend_midnight_and_future_receipt_cutoff(self):
        model = history({(910,1374322):{22:[1439], 23:[1], 24:[1]}})
        dates, cutoff = model.dates(date(2026,11,2),date(2026,10,24))
        self.assertEqual(len(dates), 0)
        dates, cutoff = model.dates(date(2026,10,25),date(2026,11,2))
        self.assertEqual(cutoff, 24)
        self.assertTrue(all((i + 3) % 7 >= 5 for i in dates))
        # Day 22 can use the next calendar day's 00:01. Day 23 cannot use
        # identical evidence beyond the training cutoff.
        found = model.passages(["910"],"1374322",np.array([22,23]),np.array([86400,86400]),cutoff)
        self.assertEqual(found.tolist(),[86490,NO_BUS])

    def test_only_catchable_minutes_inside_service_hours(self):
        model = history({(9,5):{0:[10,12,15]}, (8,5):{0:[11]}})
        ready = np.array([10*60+31])
        found = model.passages(["9","8"],"5",np.array([0]),ready,24,
                               {"9":[(900,1000)], "8":[(0,600)]})
        self.assertEqual(found[0], 15*60+30)

    def test_transfer_uses_both_witnessed_passages_and_reconciles_timing(self):
        def numeric(st):
            for rows, col, mapping in [
                ("routes",0,{"r1":"1","r2":"2"}), ("trips",0,{"r1":"1","r2":"2"}),
                ("stops",0,{"A":"11","B":"12","C":"13"}), ("stop_times",1,{"A":"11","B":"12","C":"13"})]:
                for row in st[rows][1:]:
                    row[col] = mapping[row[col]]
            st["routes"].append(["3","3","DTC"])
            for row in st["stop_times"][1:]:
                if row[0] == "dwell":
                    row[3], row[4] = row[3].replace("09:","17:"), row[4].replace("09:","17:")
            st["trips"].append(["3","s","also","shape"])
            st["stop_times"] += [["also","11",0,"08:00:00","08:00:00"],["also","12",1,"08:10:00","08:10:00"]]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            feed(folder/"test.zip", numeric)
            router = Router(folder/"test.zip",folder,None,None)
            depart = datetime(2026,10,26,7,57,tzinfo=IST)
            def days(*minutes):
                return {d:list(minutes) for d in range(31)}
            router.boarding_history = history({(1,11):days(486), (3,11):days(484), (2,12):days(493,500)})
            result = router.journeys("11","13",depart)["journeys"][0]
            buses = [leg for leg in result["legs"] if leg["mode"]=="bus"]
            self.assertEqual(len(result["legs"]),4)
            self.assertEqual({r["route_id"] for r in buses[0]["boarding_routes"]},{"1","3"})
            self.assertEqual(result["reliability"]["source"],SOURCE)
            self.assertEqual(buses[0]["departure"],"2026-10-26T08:04:30+05:30")
            self.assertEqual(buses[1]["departure"],"2026-10-26T08:20:30+05:30")
            self.assertEqual(result["arrival"],"2026-10-26T08:30:30+05:30")
            self.assertEqual(result["duration_seconds"],sum(l["seconds"] for l in result["legs"]))
            self.assertTrue(all("origin_departure" not in l for l in buses))
            self.assertEqual(buses[1]["calls"][0]["departure"],buses[1]["departure"])
            router.boarding_history = history({(1,11):{0:[486]},(2,12):{0:[500]}})
            sparse = router.journeys("11","13",depart)["journeys"][0]
            self.assertEqual(sparse["reliability"]["source"],"timetable_fallback")
            self.assertEqual(sparse["reliability"]["witnessed_days"],1)
            original = router.journeys("11","13",depart,use_boarding_history=False)["journeys"][0]
            self.assertEqual(sparse["arrival"],original["arrival"])
            primary = next(leg for leg in sparse["legs"] if leg["mode"]=="bus")
            self.assertEqual({r["route_id"] for r in primary["boarding_routes"]}, {"1","3"})
            self.assertNotIn("boarding_estimate", primary)
            self.assertIn("origin_departure", primary)

            # Good pickup history must survive a sparse change. The typical
            # first bus misses the 08:13 connection, so take the 08:25 run.
            router.boarding_history = history({(1,11):days(486), (3,11):days(484)})
            mixed = router.journeys("11","13",depart)["journeys"][0]
            first, onward = [leg for leg in mixed["legs"] if leg["mode"] == "bus"]
            self.assertEqual(first["departure"], "2026-10-26T08:04:30+05:30")
            self.assertEqual({line["route_id"] for line in first["boarding_routes"]}, {"1", "3"})
            self.assertEqual(onward["trip_id"], "late")
            self.assertNotIn("boarding_estimate", onward)
            self.assertEqual(mixed["reliability"]["source"], "mixed_boarding_evidence")
            self.assertEqual(mixed["duration_seconds"],sum(leg["seconds"] for leg in mixed["legs"]))
