from datetime import datetime
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from test_boarding_history import history
from test_router import feed
from transit.boarding_history import BoardingForecast, SOURCE, MIXED
from transit.router import Router, IST


class ServiceStrategyTest(unittest.TestCase):
    def test_an_alternate_must_arrive_in_time_for_the_connection(self):
        def service(pid, at):
            return SimpleNamespace(pid=pid, departures=[at], arrivals=[at, at+600], serves=lambda _i: True)
        primary, earlier, late = service(0, 9*3600), service(1, 9*3600-60), service(2, 9*3600+540)
        refs = {str(r.pid):(r,0,1) for r in (primary, earlier, late)}
        planner = BoardingForecast.__new__(BoardingForecast)
        planner.group = lambda *_args: (list(refs), {}, refs)
        planner.q = SimpleNamespace(
            r=SimpleNamespace(routes={k:(k,) for k in refs},
                              patterns=[SimpleNamespace(stops=["10","11"])]*3),
            next_rides=lambda pid,i,when: [refs[str(pid)][0]],
            stamp=lambda seconds: seconds)
        leg = {"route_id":"0"}
        deadline = 9*3600 + 14*60 - 90
        planner.add_other_lines(leg, primary, 0, 1, 9*3600-120, deadline)
        self.assertEqual([row["route_id"] for row in leg["boarding_routes"]], ["0", "1"])
        self.assertEqual(leg["boarding_routes"][1]["board_by_for_connection"], deadline-600)

    def test_terminal_and_drop_only_sightings_do_not_count_as_boardable(self):
        def build(t):
            t["stops"] = [t["stops"][0]] + [[str(i), str(i), 28.6, 77.1+i/1000] for i in (11,12,14,15)]
            t["routes"] = [t["routes"][0]] + [[str(i), f"Line {i}", "DTC"] for i in (1,2,3)]
            t["trips"] = [t["trips"][0]]
            t["stop_times"] = [t["stop_times"][0] + ["pickup_type"]]

            def trip(route, name, stops, times, blocked_stop=None):
                t["trips"].append([str(route), "s", name, ""])
                for i, (stop, time) in enumerate(zip(stops,times)):
                    t["stop_times"].append([name,str(stop),i,time,time,int(stop==blocked_stop)])

            for route in (1,2,3):
                trip(route, f"through-{route}", [11,12,14], ["08:10:00","08:15:00","08:20:00"])
            trip(1, "terminates-here", [15,11], ["08:00:00","08:02:00"])
            trip(2, "drop-only-here", [15,11,14], ["08:00:00","08:02:00","08:15:00"], blocked_stop=11)
            trip(3, "ends-here-later", [15,11], ["18:00:00","18:02:00"])

        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            feed(folder/"feed.zip",build)
            router=Router(folder/"feed.zip",folder,None,None)
            router.boarding_history=history({(r,11):{d:[482] for d in range(31)} for r in (1,2,3)})
            now=datetime(2026,10,26,7,59,tzinfo=IST)
            plans=router.journeys("11","14",now,max_transfers=0,limit=5)["journeys"]
            buses=[l for p in plans for l in p["legs"] if l["mode"]=="bus"]
            backed={line["route_id"] for l in buses for line in l.get("boarding_routes",())}
            self.assertEqual(backed,{"3"})
            scheduled=[l for l in buses if l["route_id"] in {"1","2"}]
            self.assertTrue(scheduled)
            self.assertTrue(all(l["departure"].endswith("08:10:00+05:30") for l in scheduled))
            router.boarding_history=history({(3,11):{0:[482]}})
            sparse=router.journeys("11","14",now,max_transfers=0,limit=5)["journeys"]
            for plan in sparse:
                bus=next(leg for leg in plan["legs"] if leg["mode"]=="bus")
                if bus["route_id"] in {"1","2"}:
                    self.assertEqual(plan["reliability"]["witnessed_days"],0)

    def test_a_still_valid_start_confirmation_survives_an_aging_last_fix(self):
        depart=datetime(2026,10,26,7,55,tzinfo=IST)
        now=int(depart.timestamp())
        proof=SimpleNamespace(next_received=now-600,expires=now+600,disputed_at=None)
        q=SimpleNamespace(depart=depart,asof=depart,days=[(0,depart.date(),{})],
                          exclusions={},instances={},position_runs={},
                          r=SimpleNamespace(patterns=[SimpleNamespace(route="7",trips=["early","later"])]),
                          eta=SimpleNamespace(confirmed_starts={(depart.date(),0,1):proof}))
        forecast = BoardingForecast(q,history({}))
        self.assertEqual(forecast.protected_runs, {(depart.date(), 0, 1)})
        self.assertEqual(forecast.restricted, set())
        run = SimpleNamespace(pid=0,service_date=depart.date(),trip="early",board_source=["schedule"],
                              live_run_id=None,position_anchor=None,forecast_calls=None,skipped=set())
        self.assertFalse(forecast.protected(run,0,0))
        run.trip = "later"
        self.assertTrue(forecast.protected(run,0,0))
        proof.disputed_at=now
        self.assertEqual(BoardingForecast(q,history({})).protected_runs,set())

    def test_lines_take_different_streets_and_short_turn_is_excluded(self):
        def build(t):
            t["stops"] = [t["stops"][0]]+[[str(i),str(i),28.6,77.1+i/1000] for i in range(11,16)]
            t["routes"] = [t["routes"][0]] + [[str(i),f"line {i}","DTC"] for i in range(1,4)]
            t["trips"] = [t["trips"][0]]
            t["stop_times"] = [t["stop_times"][0]]
            for line,trip,stops,minutes in [(1,"a",[11,12,14],[0,5,10]),(2,"b",[11,13,14],[1,6,12]),
                                           (3,"c",[11,12,14],[2,6,12]),(3,"short",[11,15],[4,12])]:
                t["trips"].append([str(line),"s",trip,""])
                for i,(s,minute) in enumerate(zip(stops,minutes)):
                    t["stop_times"].append([trip,str(s),i,f"08:{minute:02}:00",f"08:{minute:02}:00"])
            # Twelve additional eligible operator/route IDs all carry one
            # public number. The earliest service is on the final ID.
            for rid in range(20,32):
                t["routes"].append([str(rid),"shared number","DTC"])
                trip=str(rid)+"trip"
                t["trips"].append([str(rid),"s",trip,""])
                for i,s in enumerate([11,13,14]):
                    minute=[1,6,12][i]
                    t["stop_times"].append([trip,str(s),i,f"08:{minute:02}:00",f"08:{minute:02}:00"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            feed(folder/"feed.zip",build)
            router=Router(folder/"feed.zip",folder,None,None)
            model={(line,11):{d:[minute] for d in range(31)} for line,minute in [(1,495),(2,482),(3,481)]}
            for rid in range(20,32):
                model[rid,11] = {d:[480 if rid==31 else 493] for d in range(31)}
            router.boarding_history=history(model)
            query=datetime(2026,10,26,7,55,tzinfo=IST)
            journeys=router.journeys("11","14",query,max_transfers=0)["journeys"]
            plan=next(j for j in journeys if j.get("reliability",{}).get("source")==SOURCE)
            bus=next(l for l in plan["legs"] if l["mode"]=="bus")
            self.assertEqual(bus["route_id"],"31")
            self.assertEqual([s["id"] for s in bus["stops"]],["11","13","14"])
            choices={l["route_id"]:l for l in bus["boarding_routes"]}
            self.assertEqual(set(choices),{"1","2",*map(str,range(20,32))})
            self.assertEqual(choices["1"]["stop_ids"],["11","12","14"])
            self.assertEqual(choices["2"]["ride_seconds"],660)
            self.assertEqual(choices["1"]["ride_seconds"],600)
            self.assertEqual(bus["seconds"],choices["2"]["ride_seconds"])

    def test_better_supported_nearby_choice_preserves_scheduled_option(self):
        obj=BoardingForecast.__new__(BoardingForecast)
        obj.q=SimpleNamespace(start=0,preference="balanced",limit=5)
        bus=(SimpleNamespace(position_anchor=None,board_source=["schedule"]),0,1)
        fallback=(None,[bus,bus])
        later=(None,[bus])
        slow=(None,[bus])
        obj.details={id(fallback):({"source":"timetable_fallback"},[]),id(later):({"source":SOURCE},[]),
                     id(slow):({"source":SOURCE},[])}
        base=((2000,300),fallback)
        higher=((2100,310),later)
        discounted=((2600,300),slow)
        self.assertEqual(obj.prefer_evidence([base],[base,higher,discounted]),[higher,base])
        self.assertEqual(obj.prefer_evidence([base],[base,discounted]),[base])

    def test_history_only_on_the_second_bus_cannot_win_a_pickup_tie(self):
        obj = BoardingForecast.__new__(BoardingForecast)
        obj.q = SimpleNamespace(start=0,preference="balanced",limit=5)
        ride = SimpleNamespace(position_anchor=None,board_source=["schedule"])
        legs = [(ride,0,1), (ride,0,1)]
        timed = ({"seconds":42},legs,{}, {})
        observed = ({"seconds":49},list(legs),{}, {})
        obj.details = {id(timed):({"source":MIXED},[None,{"routes":["2"]}]),
                       id(observed):({"source":SOURCE},[{"routes":["1","3"]},{"routes":["2"]}])}
        entries = [((3000,742),timed),((3000,749),observed)]
        chosen = obj.prefer_evidence(entries,entries)
        self.assertIs(chosen[0][1],observed)

    def test_regular_group_at_identical_stops_can_beat_unconfirmed_short_turn_line(self):
        obj = BoardingForecast.__new__(BoardingForecast)
        stops = SimpleNamespace(stops=["board","exit"])
        next_bus = SimpleNamespace(departures=[520],serves=lambda _i:True)
        obj.q = SimpleNamespace(start=0,preference="balanced",limit=5,
                                next_rides=lambda *_: [next_bus], r=SimpleNamespace(patterns=[stops,stops]))
        obj.group = lambda *_args,other_lines=False: (["through"] if other_lines else [], {}, {})
        scheduled = SimpleNamespace(pid=0,position_anchor=None,board_source=["schedule"],departures=[100])
        regular = SimpleNamespace(pid=1,position_anchor=None,board_source=[SOURCE],departures=[600])
        specific = (None,[(scheduled,0,1)],None,None)
        group = (None,[(regular,0,1)],None,None)
        confidence = {"source":SOURCE, "witnessed_days":4, "eligible_days":5}
        obj.details = {id(specific):({"source":"timetable_fallback"},[]),
                       id(group):(confidence,[{"routes":["through"]}])}
        choices = [((900,0),specific), ((1380,0),group)]
        self.assertIs(obj.prefer_evidence(choices,choices)[0][1],group)
        confidence["witnessed_days"]=3
        self.assertIs(obj.prefer_evidence(choices,choices)[0][1],specific)


if __name__=="__main__":
    unittest.main()
