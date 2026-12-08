from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_router import feed
from test_boarding_history import history
from transit.router import Router, IST
from transit.contract import Itinerary


class MissedChangeTest(unittest.TestCase):
    def make(self, extra=True, customize=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name)

        def edit(t):
            for name, col, ids in [
                ("routes",0,{"r1":"1","r2":"2"}), ("trips",0,{"r1":"1","r2":"2"}),
                ("stops",0,{"A":"11","B":"12","C":"13"}), ("stop_times",1,{"A":"11","B":"12","C":"13"})]:
                for row in t[name][1:]:
                    row[col] = ids[row[col]]
            if extra:
                t["trips"].append(["1","s","later-first",""])
                t["stop_times"].extend([["later-first","11",0,"08:10:00","08:10:00"],
                                        ["later-first","12",1,"08:20:00","08:20:00"]])
            if customize:
                customize(t)
        feed(data/"sample.zip", edit)
        r=Router(data/"sample.zip",data,None,None)
        # Too few exact sightings for the early boarding to be reliable.
        r.boarding_history=history({(1,11):{0:[480]},(2,12):{0:[493]}})
        return r

    def result(self, when, extra=True, customize=None, depart=None, **options):
        predicted=dict(wait_seconds=when, window_seconds=28800,days=17,samples=187,
                       sighted_days=17,sighted_checks=187)
        with patch("transit.boarding_history.first_bus_forecast",side_effect=lambda *a:dict(predicted)):
            r=self.make(extra,customize)
            response=r.journeys("11","13",depart or datetime(2026,10,26,7,57,tzinfo=IST),**options)
        plan=response["journeys"][0]
        Itinerary.model_validate(plan)
        return plan

    def test_catches_real_later_connection_and_retains_earlier_option(self):
        j=self.result(12*60, max_transfers=1, limit=1)
        self.assertEqual(j["connection_update"]["status"], "replanned")
        self.assertEqual([l["trip_id"] for l in j["legs"] if l["mode"]=="bus"],["later-first","late"])
        self.assertEqual(j["arrival"][11:16],"08:35")
        self.assertEqual(j["duration_seconds"],sum(l["seconds"] for l in j["legs"]))
        self.assertEqual(j["earlier_journey"]["arrival"][11:16],"08:23")
        self.assertEqual(j["connection_update"]["missed_route"],"2")

    def test_no_invented_onward_bus_or_arrival_after_the_search_window(self):
        j=self.result(12*60,extra=False,horizon_seconds=2700)
        self.assertEqual(j["connection_update"]["status"],"no_replacement")
        self.assertNotIn("earlier_journey",j)

    def test_no_change_when_the_connection_still_works(self):
        j=self.result(3*60)
        self.assertNotIn("connection_update",j)

    def test_transfer_allowance_is_applied_again(self):
        def tighten(t):
            for row in t["stop_times"][1:]:
                if row[0]=="late" and row[1]=="12":
                    row[3]=row[4]="08:21:00"
        j=self.result(12*60,customize=tighten,horizon_seconds=2700)
        self.assertEqual(j["connection_update"]["status"], "no_replacement")
        for left,right in zip(j["legs"],j["legs"][1:]):
            self.assertEqual(left["arrival"],right["departure"])
        self.assertFalse(any(l.get("trip_id")=="later-first" for l in j["legs"]))

    def test_can_switch_to_a_different_onward_line(self):
        def add_fast(t):
            t["routes"].append(["9","Express","DTC"])
            t["trips"].append(["9","s","express",""])
            t["stop_times"].extend([["express","12",0,"08:22:00","08:22:00"],
                                    ["express","13",1,"08:31:00","08:31:00"]])
        j=self.result(12*60,customize=add_fast,limit=1)
        self.assertEqual(j["arrival"][11:16],"08:31")
        self.assertEqual([l["route"] for l in j["legs"] if l["mode"]=="bus"],["1","Express"])

    def test_replacement_respects_previous_service_day(self):
        def overnight(t):
            t["stop_times"]=[t["stop_times"][0]]+[row for row in t["stop_times"][1:]
                                                  if row[0] in ("first","later-first","early","late")]
            for row in t["stop_times"][1:]:
                row[3]=row[4]="24"+row[3][2:]
        j=self.result(12*60,customize=overnight,depart=datetime(2026,10,26,23,57,tzinfo=IST))
        self.assertEqual(j["arrival"],"2026-10-27T00:35:00+05:30")
        self.assertEqual(j["connection_update"]["typical_pickup"],"2026-10-27T00:09:00+05:30")

    def test_miss_at_second_change_keeps_first_ride_and_rebuilds_tail(self):
        def add_third(t):
            t["stops"].append(["14","Last",28.6,77.27])
            t["routes"].append(["3","3","DTC"])
            for trip, a, b in [("third","08:26:00","08:36:00"),("replacement","08:39:00","08:49:00")]:
                t["trips"].append(["3","s",trip,""])
                t["stop_times"].extend([[trip,"13",0,a,a],[trip,"14",1,b,b]])
        router=self.make(False,add_third)
        def later(history, days, cut, stop, routes, ready):
            if stop=="12":
                return dict(wait_seconds=600,window_seconds=28800,days=17,samples=187,
                            sighted_days=17,sighted_checks=187)
        with patch("transit.connections.first_bus_forecast",side_effect=later):
            result=router.journeys("11","14",datetime(2026,10,26,7,57,tzinfo=IST),limit=1)
        j=result["journeys"][0]
        self.assertEqual(j["connection_update"]["change_number"],2)
        self.assertEqual([l["trip_id"] for l in j["legs"] if l["mode"]=="bus"],
                         ["first","late","replacement"])
        self.assertEqual(j["arrival"][11:16],"08:49")
        self.assertEqual(j["duration_seconds"],sum(l["seconds"] for l in j["legs"]))
