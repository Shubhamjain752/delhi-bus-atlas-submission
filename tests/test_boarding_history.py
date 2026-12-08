from datetime import date, datetime
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from test_router import feed
from transit.boarding_history import BoardingForecast, BoardingHistory, MIXED, NO_BUS, SOURCE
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
    def test_pickup_context_counts_dates_once_and_does_not_infer_a_cancellation(self):
        model = history({(1,11): {0:[480,482], 1:[479], 2:[511], 4:[485]},
                         (2,11): {0:[481], 3:[510]}})
        f = BoardingForecast.__new__(BoardingForecast)
        f.history, f.days, f.cut = model, np.arange(4), 4
        # At 08:00:30 the inclusive half-hour contains sightings on days 0 and 3.
        self.assertEqual(f.pickup_context("11", ["1", "2"], 28830),
                         dict(days=2, eligible_days=4, window_seconds=1800))
        self.assertEqual(f.pickup_context("11", ["3"], 28830)["days"], 0)

    def test_alternative_boarding_times_include_the_final_walk_and_keep_the_date(self):
        from transit.router import alternative_exit
        plan = {"arrival": "2026-12-04T00:16:00+05:30"}
        other = {"egress_walk_seconds": 240, "legs": [
            {"mode": "walk"},
            {"mode": "bus", "boarding_routes": [
                {"route_id": "1", "ride_seconds": 300},
                {"route_id": "2", "ride_seconds": 900},
                {"route_id": "3", "ride_seconds": 600},
            ]},
        ]}
        result = alternative_exit(plan, other, ["2", "3"])
        self.assertEqual(result["board_by_to_match_arrival"], {
            "2": "2026-12-03T23:57:00+05:30", "3": "2026-12-04T00:02:00+05:30",
        })

    def test_other_exits_require_the_same_platform_a_new_line_and_a_short_final_walk(self):
        forecast = BoardingForecast.__new__(BoardingForecast)
        forecast.branches = {}
        forecast.details = {}
        patterns = []
        forecast.q = SimpleNamespace(r=SimpleNamespace(patterns=patterns))
        def direct(board, exit_id, walk, lines):
            ride = SimpleNamespace(pid=len(patterns))
            patterns.append(SimpleNamespace(stops=[board, exit_id]))
            item = (None, [(ride, 0, 1)], None, {"seconds": walk})
            model = {"routes": list(lines), "trip_details": {
                route: {"ride_seconds": seconds} for route, seconds in lines.items()}}
            forecast.details[id(item)] = ({"source": SOURCE}, [model])
            return (1100, walk), item

        first = {"mode": "bus", "from": {"id": "A"}, "to": {"id": "X"}, "route_id": "1",
                 "boarding_routes": [{"route_id": "1"}, {"route_id": "2"}]}
        plan = {"legs": [first], "ride_seconds": 600, "egress_walk_seconds": 100}
        useful = direct("A", "Y", 200, {"2": 500, "3": 600, "4": 950})
        others = [direct("B", "Y", 100, {"5": 300}), direct("A", "Z", 401, {"6": 200}),
                  direct("A", "X", 100, {"7": 300}), direct("A", "Z", 100, {"2": 400})]
        self.assertEqual(forecast.other_exits(plan, [useful, *others]), [(useful[1], ["3"])])

    def test_repeated_platform_lookups_respect_each_connection_time_and_service_window(self):
        model = history({(1, 11): {0: [480, 500]}})
        forecast = BoardingForecast.__new__(BoardingForecast)
        forecast.history, forecast.days, forecast.cut = model, np.array([0]), 1
        forecast.passage_cache = {}
        windows = {"1": [(0, 86400)]}
        def lookup(ready, limit=5400):
            return int(forecast.line_passages("1", "11", ready, windows, limit)[0])
        with patch.object(model, "passages", wraps=model.passages) as read:
            self.assertEqual(lookup(28800), 28830)
            self.assertEqual(lookup(28800), 28830)
            self.assertEqual(read.call_count, 1)
            self.assertEqual(lookup(np.array([28831])), 30030)
            self.assertEqual(lookup(np.array([28831]), 60), NO_BUS)
            windows["1"] = [(29000, 86400)]
            self.assertEqual(lookup(28800), 30030)

    def test_well_observed_direct_bus_can_replace_a_timetable_change(self):
        forecast = BoardingForecast.__new__(BoardingForecast)
        forecast.q = SimpleNamespace(preference="balanced", limit=3, start=0)
        ride = SimpleNamespace(position_anchor=None, board_source=["timetable"])
        change = ({}, [(ride, 0, 1)] * 2, {}, {})
        direct = ({}, [(ride, 0, 1)], None, {})
        first = ((1500, 60), change)
        history = dict(source=SOURCE, witnessed_days=8, eligible_days=10)
        forecast.details = {id(change): (dict(source="timetable_fallback"), []),
                            id(direct): (history, [dict(routes=["1"])])}

        def winner(arrival=1610, walk=200):
            entries = [first, ((arrival, walk), direct)]
            return forecast.prefer_evidence(entries, entries)[0][1]

        self.assertIs(winner(), direct)
        self.assertIs(winner(arrival=1651), change)
        # An extra second beyond the old five-minute cutoff is no veto.
        self.assertIs(winner(walk=361), direct)
        history["witnessed_days"] = 7
        self.assertIs(winner(), change)
        history["witnessed_days"] = 10
        ride.board_source[0] = "live"
        self.assertIs(winner(), change)

    def test_close_finishes_offer_a_wait_alternative_without_replacing_the_recommendation(self):
        forecast = BoardingForecast.__new__(BoardingForecast)
        forecast.q = SimpleNamespace(preference="balanced", limit=2, start=0)
        first = ((1600, 160), ({"seconds": 160}, [(SimpleNamespace(departures=[460]), 0, 1)], None, {}))
        other = ((1620, 161), ({"seconds": 161}, [(SimpleNamespace(departures=[461]), 0, 1)], None, {}))
        def evidence(wait, spread):
            return dict(source=SOURCE, witnessed_days=10, eligible_days=10,
                        typical_wait_seconds=150, cautious_wait_seconds=wait, arrival_spread_seconds=spread)
        base, challenger = evidence(900, 200), evidence(300, 220)
        forecast.details = {id(first[1]): (base, [{}]), id(other[1]): (challenger, [{}])}
        def choose(candidate=other):
            forecast.shorter_wait = None
            return forecast.prefer_evidence([first, candidate], [first, candidate])
        self.assertEqual(choose(), [first, other])
        self.assertIs(forecast.shorter_wait, other[1])
        forecast.q.limit = 1
        self.assertEqual(forecast.prefer_evidence([first], [first, other]), [first])
        forecast.q.limit = 2
        self.assertEqual(choose(((1800, 161), other[1]))[0], first)
        self.assertIsNone(forecast.shorter_wait)
        self.assertEqual(choose(((1620, 300), other[1]))[0], first)
        self.assertIs(forecast.shorter_wait, other[1])
        challenger["arrival_spread_seconds"] = 1200
        self.assertEqual(choose()[0], first)
        self.assertIsNone(forecast.shorter_wait)
        challenger["arrival_spread_seconds"] = 220
        challenger["witnessed_days"] = 8
        self.assertEqual(choose()[0], first)
        self.assertIsNone(forecast.shorter_wait)
        challenger["witnessed_days"] = 10
        challenger["cautious_wait_seconds"] = 910
        other[1][1][0][0].departures[0] = 180
        self.assertEqual(choose(), [first, other])
        self.assertIs(forecast.shorter_wait, other[1])
        challenger.pop("cautious_wait_seconds")
        self.assertEqual(choose()[0], first)
        self.assertIsNone(forecast.shorter_wait)
        forecast.q.preference = "earliest"
        self.assertEqual(choose()[0], first)

    def test_supported_earlier_connection_can_justify_a_slightly_longer_walk(self):
        query = SimpleNamespace(preference="balanced",limit=2)
        forecast = BoardingForecast.__new__(BoardingForecast)
        forecast.q = query
        rides = [(object(),0,1),(object(),0,1)]
        short = ((2200,350), ({},rides,{},{}))
        early = ((2140,550), ({},rides,{},{}))
        evidence = dict(source=SOURCE,witnessed_days=8,eligible_days=10)
        forecast.details = {
            id(short[1]): (dict(source=MIXED,witnessed_days=0,eligible_days=10),[{"routes":["1"]},None]),
            id(early[1]): (evidence,[{},{}]),
        }
        def select(candidate):
            return forecast.prefer_evidence([short,candidate],[candidate,short])[0]
        with patch.object(forecast,"protected",return_value=False):
            self.assertIs(select(early),early)
            self.assertIs(select(((2140,650),early[1]))[1],early[1])
            self.assertIs(select(((2201,550),early[1])),short)
            evidence["witnessed_days"] = 7
            self.assertIs(select(early),short)
        evidence["witnessed_days"] = 10
        with patch.object(forecast,"protected",return_value=True):
            self.assertIs(select(early),short)

    def test_keep_nearby_boardings_until_after_wait_and_final_walk(self):
        # Both stops serve the same line. The timetable favours boarding at
        # home, but the nearby stop also gets a frequent short working.
        def edit(st):
            st['stops'][1:] = [['11','Home',28.6,77.2], ['12','Nearby',28.6,77.201],
                               ['13','Office',28.6,77.24]]
            st['routes'][1:] = [['1','1','DTC']]
            st['trips'][1:] = [['1','s','through',''], ['1','s','short','']]
            st['stop_times'][1:] = [
                [trip,stop,i,time,time] for trip, calls in [
                    ('through',[('11','08:00:00'),('12','08:02:00'),('13','08:15:00')]),
                    ('short',[('12','08:10:00'),('13','08:23:00')])]
                for i,(stop,time) in enumerate(calls)]
            st['stops'].append(['14','Beyond',28.6,77.27])
            st['routes'].append(['2','2','DTC'])
            for trip, start, end in [('early','08:20:00','08:30:00'),('late','08:50:00','09:00:00')]:
                st['trips'].append(['2','s',trip,''])
                st['stop_times'].extend([[trip,'13',0,start,start],[trip,'14',1,end,end]])

        class Streets:
            def route(self, a, b, **kwargs):
                return dict(seconds=100,distance_m=125,geometry=[a,b],source='test')

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            feed(folder/'test.zip', edit)
            router = Router(folder/'test.zip',folder,Streets(),None)
            router.boarding_history = history({
                (1,11):{d:[509] for d in range(31)},
                (1,12):{d:[483,511] for d in range(31)},
                (2,13):{d:[500,530] for d in range(31)}})
            depart = datetime(2026,10,26,7,57,tzinfo=IST)
            for preference in ('earliest','balanced'):
                trip = router.journeys('11','13',depart,preference=preference)['journeys'][0]
                bus = next(l for l in trip['legs'] if l['mode']=='bus')
                self.assertEqual(bus['from']['id'],'12')
                self.assertEqual(trip['arrival'],'2026-10-26T08:16:30+05:30')
                self.assertEqual(trip['duration_seconds'],sum(l['seconds'] for l in trip['legs']))
                onward = router.journeys('11','14',depart,preference=preference)['journeys'][0]
                buses = [l for l in onward['legs'] if l['mode']=='bus']
                self.assertEqual([l['from']['id'] for l in buses],['12','13'])
                self.assertEqual(onward['arrival'],'2026-10-26T08:30:30+05:30')
                self.assertEqual(onward['connection_update']['status'], 'backup')
                self.assertEqual(onward['backup_journey']['arrival'], '2026-10-26T09:00:00+05:30')
                self.assertEqual(onward['duration_seconds'],sum(l['seconds'] for l in onward['legs']))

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
