"""Reproduce the walk and transfer comparison without giving outcomes to the router.

Write forecasts first, one process per checkout. The score command is the only
step that opens a GPS passage index. See docs/connection-study.md.
"""
import argparse
import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean

from tools.december_panel import score_one
from tools.freeze_december_panel import FEED, atlas_plan, build
from tools.pickup_comparison import ROOT, atlas, evidence_file


def requests(follow_up=False):
    path = ROOT / "docs" / ("connection-follow-up.csv" if follow_up else "connection-requests.csv")
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    expected = ("4af035fe0636e2af8d73d8f5c4e2d33123155692e88b51e8fcb04499a06ae093" if follow_up
                else "dea95d98d3427cbe88500edae06f6a8d2f8083d2a5d8894a023455702c5b4b19")
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("Use the registered requests")
    return list(csv.DictReader(raw.decode().splitlines()))


def forecast(args):
    root = args.checkout.resolve()
    if args.planner == "raftaar":
        _, predict = build("raftaar", root, ROOT / FEED, {})
    else:
        predict = atlas(root)
    with args.output.open("x", encoding="utf8") as out:
        for case in requests(args.follow_up):
            row = predict(case, datetime.fromisoformat(case["depart"]))
            print(json.dumps(dict(case=case, **row), default=float, allow_nan=False), file=out, flush=True)


def read_arm(path,follow_up=False):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if [r["case"] for r in rows] != requests(follow_up):
        raise ValueError(f"{path} must include all requests in order, even searches with no bus")
    return rows


def seconds(t):
    return datetime.fromisoformat(t).timestamp()


def opportunities(plan, observed):
    """Could the simulated rider reach the next stop by the advertised time?

    Both ends of the observed arrival interval must agree. A delayed onward
    bus could still be caught, so this measures the planned deadline only.
    """
    for i, seen in enumerate(json.loads(observed["trace"] or "[]")[:len(plan["legs"])-1]):
        if not seen.get("alight_lower") or not seen.get("alight_upper"):
            break
        leg = plan["legs"][i+1]
        if not leg.get("departure"):
            break
        latest = seconds(leg["departure"]) - plan["transfer_walks"][i] - 90
        yield ("in_time" if seen["alight_upper"] <= latest else
               "late" if seen["alight_lower"] > latest else "uncertain")


def ready_intervals(case, plan, observed):
    """Seconds from departure until the rider could be ready at each change.

    Keep the GPS interval instead of calling a borderline change a miss.
    Do not infer exact timetable deadlines for frequency-based forecasts.
    """
    start = seconds(case["depart"])
    result = []
    for i, seen in enumerate(json.loads(observed["trace"] or "[]")[:len(plan["legs"])-1]):
        if not seen.get("alight_lower") or not seen.get("alight_upper"):
            break
        allowance = plan["transfer_walks"][i] + 90
        result.append([round(seen["alight_"+k]+allowance-start) for k in ("lower","upper")])
    return json.dumps(result, separators=(",",":"))


def misses_planned_change(plan, typical):
    """Check the planner's own clocks, independently of subsequent GPS."""
    if not plan or len(plan["legs"]) < 2 or not typical:
        return ""
    first, onward = plan["legs"][:2]
    ride = seconds(first["arrival"]) - seconds(first["departure"])
    ready = seconds(typical) + ride + plan["transfer_walks"][0] + 90
    return int(ready > seconds(onward["departure"]))


def record(case, name, plan, first, visits, end, check):
    r = score_one(case, name, plan, visits, end, check)
    bus = next((l for l in first.get("legs", []) if l["mode"] == "bus"), {})
    typical = (bus.get("first_bus_forecast") or {}).get("at")
    time = seconds(typical)-seconds(case["depart"]) if typical else r["pickup_prediction_s"]
    actual = (r["pickup_lo"]+r["pickup_hi"])/2 if r["pickup_lo"] != "" else None
    legs = plan["legs"] if plan else []
    status = (first.get("connection_update") or {}).get("status", "")
    walks = [l for l in first.get("legs",[]) if l["mode"]=="walk"]
    automatic = sum(bool(l.get("estimated")) for l in walks) if first else ""
    return dict(id=case["id"], planner=name, depart=case["depart"], found=int(bool(plan)),
                buses=" / ".join(l["route"] for l in legs), board=legs[0]["board"] if legs else "",
                platforms=" / ".join(str(l["board"])+"-"+str(l["alight"]) for l in legs),
                boarding_lines=" / ".join("+".join(dict.fromkeys([l["route"]]+
                    [r["route"] for r in l.get("boarding_routes",[])]+
                    [r["route"] for r in l.get("exit_by_route",{}).values() if "route" in r])) for l in legs),
                predicted_arrival=r["forecast"], walk=r["walk_basis"], walk_s=r["walk_s"],
                automatic_walks=automatic, barrier=int(any(l.get("possible_barrier") for l in walks)) if first else "",
                changes=r["changes"], update=status, observed=r["status"],
                typical_misses_first_change=misses_planned_change(plan,typical),
                pickup_lo_s=r["pickup_lo"], pickup_hi_s=r["pickup_hi"],
                planned_pickup_s=r["pickup_prediction_s"], pickup_error_s=r["pickup_error_s"],
                typical_or_plan_s=time, typical_error_s=time-actual if actual is not None else "",
                finish_lo_s=r["finish_lo"], finish_hi_s=r["finish_hi"], finish_error_s=r["finish_error_s"],
                onward_departures=" ".join(l.get("departure","") for l in legs[1:]).strip(),
                ready_intervals_s=ready_intervals(case,plan,r) if plan else "",
                change_deadlines=" ".join(opportunities(plan,r)) if plan else "")


def compact_card(card):
    """Only what the scorer needs beyond the published bus directions."""
    if not card:
        return {}
    info = card.get("connection_update") or {}
    legs = []
    for leg in card["legs"]:
        if leg["mode"] == "walk":
            legs.append(dict(mode="walk",estimated=bool(leg.get("estimated")),
                             possible_barrier=bool(leg.get("possible_barrier"))))
        elif leg["mode"] == "bus":
            forecast = leg.get("first_bus_forecast") or {}
            legs.append(dict(mode="bus",first_bus_forecast=dict(at=forecast.get("at"))))
    return dict(connection_update=info,legs=legs)


def cards(arms,follow_up=False):
    for label, path in arms:
        for row in read_arm(Path(path),follow_up):
            case = row["case"]
            details = row.get("details") or {}
            when = datetime.fromisoformat(case["depart"])
            cards = [(label,row["plan"],details.get("first") or {})]
            for change in details.get("changes",[]):
                if change["rank"] > 1:
                    name = label+"_option_"+str(change["rank"])
                    cards.append((name,atlas_plan(change["plan"],when),change["plan"]))
            for name,plan,card in cards:
                yield case,name,plan,compact_card(card)
                for key in ("earlier_journey", "backup_journey"):
                    extra = card.get(key)
                    if extra:
                        yield case,name+"_"+key,atlas_plan(extra,when),compact_card(extra)


def pack(args):
    """Archive the actual choices before scoring. No raw tracking data or machine paths."""
    data = b"".join((json.dumps([c["id"],name,plan,card],sort_keys=True,allow_nan=False,
                                separators=(",",":"))+"\n").encode()
                    for c,name,plan,card in cards(args.arm,args.follow_up))
    with args.output.open("xb") as fp:
        fp.write(gzip.compress(data,mtime=0))


def unpack(path,cases):
    by_id = {c["id"]:c for c in cases}
    seen = set()
    with gzip.open(path,"rt",encoding="utf8") as fp:
        for line in fp:
            key,name,plan,card = json.loads(line)
            if (key,name) in seen:
                raise ValueError("Duplicate forecast")
            seen.add((key,name))
            yield by_id[key],name,plan,card
    if any((key,name) not in seen for key in by_id for name in MAIN):
        raise ValueError("Missing first choice")


def score(args):
    from tools.score_heldout_journeys import Router, branch_checker, observation_keys, read_visits
    router = Router(ROOT/FEED, ROOT/"data", None, None)
    cases = requests(args.follow_up)
    forecasts = list(unpack(args.saved,cases) if args.saved else cards(args.arm,args.follow_up))
    with args.output.open("x",encoding="utf8",newline="") as fp:
        writer = None
        for day in sorted({r["depart"][:10] for r in cases}):
            rows = [r for r in forecasts if r[0]["depart"].startswith(day)]
            folder = {"10":args.october, "11":args.november, "12":args.december}[day[5:7]]
            index, end = evidence_file(folder, day, [r[0] for r in rows])
            keys = {k for _,_,plan,_ in rows if plan for leg in plan["legs"] for k in observation_keys(leg)}
            visits = read_visits(index,keys)
            check = branch_checker(router,datetime.fromisoformat(day).date())
            for args_row in rows:
                row = record(*args_row,visits,end,check)
                if writer is None:
                    writer = csv.DictWriter(fp,fieldnames=row,lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
            fp.flush()
            print(day,len(rows),flush=True)


MAIN = ("old","new","raftaar","promon")


def compare(a, b, field):
    """Match requests before taking absolute values. Preserve ties and the sample size."""
    common = sorted(k for k in a.keys() & b.keys() if a[k][field] != "" and b[k][field] != "")
    if not common:
        return (0,None,None,0,0,0)
    aa,bb = zip(*[(abs(float(a[k][field])),abs(float(b[k][field]))) for k in common])
    return (len(common),round(mean(aa)/60,2),round(mean(bb)/60,2),
            sum(x<y for x,y in zip(aa,bb)),sum(x>y for x,y in zip(aa,bb)),sum(x==y for x,y in zip(aa,bb)))


def summary(args):
    with args.results.open(encoding="utf-8-sig",newline="") as fp:
        rows = list(csv.DictReader(fp))
    expected = {r["id"] for r in requests(args.follow_up)}
    for arm in MAIN:
        ids = [r["id"] for r in rows if r["planner"] == arm]
        if len(ids)!=len(expected) or set(ids)!=expected:
            raise ValueError("Need exactly one first choice per request for "+arm)
    print("Errors are mean absolute minutes on the same requests. W/L/T are for revised Atlas.")
    for label,subset in (("All",rows),("October",[r for r in rows if r["depart"][5:7]=="10"]),
                         ("November and December",[r for r in rows if r["depart"][5:7]!="10"])):
        print("\n"+label)
        by = {arm:{r["id"]:r for r in subset if r["planner"]==arm} for arm in MAIN}
        print("Planner / requests / bus plans / pickups / simulated finishes")
        for arm,table in by.items():
            print(arm,len(table),sum(int(r["found"]) for r in table.values()),
                  *[sum(r[k]!="" for r in table.values()) for k in ("pickup_error_s","finish_error_s")])
        for field in ("pickup_error_s","typical_error_s","finish_error_s"):
            print(field," / paired / revised / other / W / L / T")
            for arm in ("old","raftaar","promon"):
                print(arm,*compare(by["new"],by[arm],field))
            shared = set.intersection(*[{k for k,r in v.items() if r[field]!=""} for v in by.values()])
            print("Same requests for all four",len(shared),
                  {a:round(mean(abs(float(v[k][field])) for k in shared)/60,2) for a,v in by.items() if shared})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    make = commands.add_parser("forecast")
    make.add_argument("output",type=Path)
    make.add_argument("--checkout",type=Path,default=ROOT)
    make.add_argument("--planner",choices=["atlas","raftaar"],default="atlas")
    make.set_defaults(run=forecast)
    archive = commands.add_parser("pack")
    archive.add_argument("output",type=Path)
    archive.add_argument("--arm",action="append",nargs=2,required=True,metavar=("NAME","FORECAST"))
    archive.set_defaults(run=pack)
    evaluate = commands.add_parser("score")
    evaluate.add_argument("output",type=Path)
    inputs = evaluate.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--arm",action="append",nargs=2,metavar=("NAME","FORECAST"))
    inputs.add_argument("--saved",type=Path)
    for month in ("october","november","december"):
        evaluate.add_argument("--"+month,type=Path,required=True)
    evaluate.set_defaults(run=score)
    report = commands.add_parser("summary")
    report.add_argument("results",type=Path)
    report.set_defaults(run=summary)
    for command in (make,archive,evaluate,report):
        command.add_argument("--follow-up",action="store_true",help="Use the separate 112 requests for the final order check.")
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
