from datetime import datetime
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from test_boarding_history import history
from test_router import feed
from transit.boarding_history import BoardingForecast, SOURCE
from transit.router import Router, IST


class ServiceStrategyTest(unittest.TestCase):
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

    def test_a_still_valid_start_confirmation_survives_an_aging_last_fix(self):
        depart=datetime(2026,10,26,7,55,tzinfo=IST)
        now=int(depart.timestamp())
        proof=SimpleNamespace(next_received=now-600,expires=now+600,disputed_at=None)
        q=SimpleNamespace(depart=depart,asof=depart,days=[(0,depart.date(),{})],
                          exclusions={},instances={},position_runs={},r=SimpleNamespace(patterns=[SimpleNamespace(route="7")]),
                          eta=SimpleNamespace(confirmed_starts={(depart.date(),0,1):proof}))
        self.assertEqual(BoardingForecast(q,history({})).restricted,{"7"})
        proof.disputed_at=now
        self.assertEqual(BoardingForecast(q,history({})).restricted,set())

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
        # These small placeholders only express the number of rides.
        fallback=(None,[1,2])
        later=(None,[2])
        slow=(None,[3])
        obj.details={id(fallback):({"source":"timetable_fallback"},[]),id(later):({"source":SOURCE},[]),
                     id(slow):({"source":SOURCE},[])}
        base=((2000,300),fallback)
        higher=((2100,310),later)
        discounted=((2600,300),slow)
        self.assertEqual(obj.prefer_evidence([base],[base,higher,discounted]),[higher,base])
        self.assertEqual(obj.prefer_evidence([base],[base,discounted]),[base])


if __name__=="__main__":
    unittest.main()
