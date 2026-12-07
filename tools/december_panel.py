"""Replay all frozen first choices, or recompute paired statistics from the public rows."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.freeze_december_panel import ARMS, FEED, LOCK, digest, dumps, requests

# Recorded together before running the first planner. An external time authority did not sign these.
REGISTRATION = {
    "december-protocol.md":"b2ec705c6f18a000d444bf8f9ea5faa9a22337d588342b2c577e858fb72953be",
    "december-requests.csv":LOCK,
    "december-exclusions.csv":"6075dce368f43d7bd1ef126a2623620a0f5d169c18a243ee890e8e33f258a035",
    "register_december_panel.py":"8fd4913d99ac59ecd007188db1de9329a3eadaaf277110af97ae04d1f7bf19d0",
}


def validate(rows,cases,arms=ARMS):
    expected = {(c["id"],arm):c for c in cases for arm in arms}
    if len(expected)!=len(cases)*len(arms) or len(rows)!=len(expected):
        raise ValueError("Incomplete or duplicated panel")
    for r in rows:
        c=expected.pop((r["id"],r["arm"]),None)
        if c is None or any(r[k]!=v for k,v in c.items()):
            raise ValueError("Mismatched or duplicate request")


def epoch(stamp):
    dt = datetime.fromisoformat(stamp)
    if dt.tzinfo is None:
        raise ValueError("Offset required")
    return int(dt.timestamp())


def walking(j):
    """Flag uncertainty across the full choice, including any offered alternative final walk."""
    ways = [s for w in j["walks"] for s in w]
    for alt in j["legs"][-1].get("exit_by_route",{}).values():
        ways.extend(alt["walk_detail"])
    if any(s.get("estimated") or s.get("unverified") or
           s["source"] not in ("same_stop","OpenStreetMap pedestrian network") for s in ways):
        return "estimated"
    if any(s.get("inferred_crossing_access_m") or s.get("includes_arterial_without_mapped_sidewalk")
           or s.get("alternate_snap") for s in ways):
        return "mapped_with_caution"
    return "mapped" if any(s["seconds"] for s in ways) else "at_platform"


def score_one(case,arm,j,visits,stop,check):
    from tools.score_heldout_journeys import follow
    start=epoch(case["depart"])
    horizon=min(start+14400,stop)
    row=dict(case,arm=arm,changes="",walk_basis="",walk_s="",transfer_walks="",forecast="",pickup_prediction_s="",
             status="no_bus_plan",horizon_s=horizon-start,pickup_lo="",pickup_hi="",pickup_error_s="",
             finish_lo="",finish_hi="",finish_error_s="",used_other_exit="",trace="",plan="")
    if not j:
        return row
    legs=j["legs"]
    if len(j["transfer_walks"])!=len(legs)-1:
        raise ValueError("Need a separate walk for each change")
    hit=follow(j,visits,start,horizon,check,90)
    row.update(changes=len(legs)-1,walk_basis=walking(j),walk_s=j["walk_seconds"],
               transfer_walks=dumps(j["transfer_walks"]),forecast=j["arrival"],
               pickup_prediction_s=j["pickup_prediction_s"],status=hit["status"],plan=dumps(j))
    # A recorded pickup remains usable when its own exit, or a later leg, is unresolved.
    accepted_last=hit["status"] in ("complete","same_bus_exit_unobserved","bus_returned_to_boarding_stop_before_exit")
    trace=[]
    for i,observed in enumerate(hit["legs"]):
        trace.append(observed)
        if i==len(hit["legs"])-1 and not accepted_last:
            break
        rid=str(observed["route_id"])
        routes=legs[i].get("boarding_routes",[])+list(legs[i].get("exit_by_route",{}).values())
        deadlines=[epoch(x["board_by_for_connection"]) for x in routes
                   if str(x["route_id"])==rid and x.get("board_by_for_connection")]
        if deadlines and observed["board_upper"]>min(deadlines):
            row["status"]="connection_deadline_not_verified"
            break
        if i==0:
            lo,hi=observed["board_lower"]-start,observed["board_upper"]-start
            row.update(pickup_lo=lo,pickup_hi=hi,pickup_error_s=j["pickup_prediction_s"]-(lo+hi)/2)
        if i==len(legs)-1:
            row["used_other_exit"]=int("exit_walk_seconds" in observed)
    # The existing strict helper returns no vehicle or track identifiers.
    row["trace"]=dumps(trace)
    if row["status"]=="complete":
        row.update(finish_lo=hit["arrival_lower"]-start,finish_hi=hit["arrival_upper"]-start,
                   finish_error_s=hit["forecast_error_seconds"])
    return row


def replay(args,cases):
    # Use a single fixed schedule and branch checker for every arm.
    sys.path.insert(0,str(args.atlas.resolve()))
    from tools.score_heldout_journeys import Router,branch_checker,observation_keys,read_visits
    forecasts=[]
    files=[Path(__file__),Path(__file__).with_name("freeze_december_panel.py")]
    files.extend(Path(sys.modules["tools."+name].__file__) for name in
                 ("score_heldout_journeys","score_simulated_rides"))
    evidence=dict(requests_sha256=LOCK,registration_date="2026-12-05",registration_sha256=REGISTRATION,
                  published_revisions=dict(previous="fa1ae07cfd966430c7a702f0fc1634eb0bbe9871",
                                           current_and_opt_in="83d44fd0f742d673357b8415928b4bf2f126b8a0",
                                           raftaar="46acff687c4e3da8068da7354db809bb56bdaf30"),
                  forecasts={},gps_indices={},
                  scorer={p.name:digest(p) for p in files})
    gtfs=args.atlas/FEED
    for arm in ARMS:
        src=args.runs/(arm+".jsonl")
        meta=json.loads((args.runs/(arm+".inputs.json")).read_bytes())
        if meta["requests"]!=LOCK or meta["gtfs"]!=digest(gtfs) or meta["arm"]!=arm or meta["live"]:
            raise ValueError("Frozen inputs do not match")
        forecasts.extend(map(json.loads,src.read_bytes().splitlines()))
        evidence["forecasts"][arm]=dict(sha256=digest(src),inputs=meta)
    validate(forecasts,cases)
    router=Router(gtfs,args.atlas/"data",None,None)
    rows=[]
    for day in sorted({r["depart"][:10] for r in cases}):
        date=datetime.fromisoformat(day).date()
        batch=[r for r in forecasts if r["depart"][:10]==day]
        index=(args.december if date.month==12 else args.october)/(day+".npz")
        stop=epoch((date+timedelta(days=1)).isoformat()+"T00:00:00+05:30")-1
        if date.month==12:
            recording=json.loads(index.with_suffix(".json").read_bytes())
            stop=recording["to_receipt"]
            if stop!=epoch("2026-12-03T07:34:39+05:30") or recording["index_sha256"]!=digest(index):
                raise ValueError("Different December recording")
        evidence["gps_indices"][day]=dict(sha256=digest(index),last_allowed_epoch=stop)
        wanted={k for r in batch if r["plan"] for l in r["plan"]["legs"] for k in observation_keys(l)}
        visits=read_visits(index,wanted)
        check=branch_checker(router,date)
        for r in batch:
            case={k:r[k] for k in cases[0]}
            row=score_one(case,r["arm"],r["plan"],visits,stop,check)
            row.update(other_exit_suggestions=r["other_exits"],option_count=r["option_count"],walk_only=int(r["walk_only"]))
            rows.append(row)
    validate(rows,cases)
    with args.csv.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    evidence["cases_sha256"]=digest(args.csv)
    with args.provenance.open("x",encoding="utf8",newline="\n") as f:
        json.dump(evidence,f,indent=2,sort_keys=True)
        f.write("\n")


def stats(values):
    if not values:
        return dict(n=0)
    return dict(n=len(values),mae_min=round(mean(map(abs,values))/60,3),
                median_absolute_min=round(median(map(abs,values))/60,3),
                signed_mean_min=round(mean(values)/60,3),within_10_min=sum(abs(v)<=600 for v in values))


def paired(a,b,endpoint):
    k=endpoint+"_error_s"
    matching=[(x,b[i]) for i,x in a.items() if i in b and x[k]!="" and b[i][k]!=""]
    xs,ys=([float(pair[i][k]) for pair in matching] for i in (0,1))
    wins=sum(abs(x)<abs(y) for x,y in zip(xs,ys))
    losses=sum(abs(x)>abs(y) for x,y in zip(xs,ys))
    result=dict(current=stats(xs),other=stats(ys),closer=[wins,losses,len(xs)-wins-losses])
    if matching and endpoint=="finish":
        early=sum(int(x["finish_hi"])<int(y["finish_lo"]) for x,y in matching)
        late=sum(int(y["finish_hi"])<int(x["finish_lo"]) for x,y in matching)
        savings=[(int(y["finish_lo"])+int(y["finish_hi"])-int(x["finish_lo"])-int(x["finish_hi"]))/120
                 for x,y in matching]
        result.update(earlier_later_overlap=[early,late,len(xs)-early-late],
                      mean_minutes_saved=round(mean(savings),3),median_minutes_saved=round(median(savings),3),
                      both_direct=sum(int(x["changes"])==int(y["changes"])==0 for x,y in matching))
    return result


def coverage(rows):
    plans=[r for r in rows if r["changes"]!=""]
    return dict(requests=len(rows),plans=len(plans),walks=dict(Counter(r["walk_basis"] for r in plans)),
                status=dict(Counter(r["status"] for r in rows)),
                pickup=stats([float(r["pickup_error_s"]) for r in rows if r["pickup_error_s"]!=""]),
                finish=stats([float(r["finish_error_s"]) for r in rows if r["finish_error_s"]!=""]))


def summarise(rows):
    out={}
    selections={"fresh":lambda r:True,"december":lambda r:r["depart"][5:7]=="12",
                "october":lambda r:r["depart"][5:7]=="10",
                "night":lambda r:r["band"]=="00:40",
                "weekend":lambda r:datetime.fromisoformat(r["depart"]).weekday()>=5,
                "weekday_peak":lambda r:datetime.fromisoformat(r["depart"]).weekday()<5 and r["band"] in ("07:45","09:15","17:45"),
                "midday":lambda r:r["band"]=="13:20",
                **{k:lambda r,k=k:r["kind"]==k for k in ("busy","city","long")},"diagnostic":lambda r:True}
    for name,keep in selections.items():
        sample="diagnostic" if name=="diagnostic" else "fresh"
        batch=[r for r in rows if r["sample"]==sample and keep(r)]
        arms={a:{r["id"]:r for r in batch if r["arm"]==a} for a in ARMS}
        counts={}
        for a,group in arms.items():
            counts[a]=coverage(list(group.values()))
            counts[a]["by_changes"]={str(n):coverage([r for r in group.values() if str(r["changes"])==str(n)])
                                     for n in range(4) if any(str(r["changes"])==str(n) for r in group.values())}
        comparisons={}
        for b in ("previous","raftaar"):
            change=Counter(("both" if x["plan"] and arms[b][i]["plan"] else "current_only" if x["plan"] else
                            "other_only" if arms[b][i]["plan"] else "neither") for i,x in arms["current"].items())
            comparisons[b]=dict(coverage=dict(change),**{k:paired(arms["current"],arms[b],k) for k in ("pickup","finish")})
        extra=[r for i,r in arms["opt_in"].items() if r["plan"] and not arms["current"][i]["plan"]]
        lost=sum(bool(r["plan"]) and not arms["opt_in"][i]["plan"] for i,r in arms["current"].items())
        out[name]=dict(arms=counts,paired=comparisons,opt_in_additions=coverage(extra),opt_in_losses=lost)
    return out


def aggregate_rows(results):
    """One row per sample and planner, with matched columns populated only for the two comparators."""
    for name,group in results.items():
        for arm,totals in group["arms"].items():
            paired_result=group["paired"].get(arm,{})
            row=dict(group=name,arm=arm,requests=totals["requests"],plans=totals["plans"])
            for k in ("at_platform","mapped","mapped_with_caution","estimated"):
                row[k]=totals["walks"].get(k,0)
            for count in range(4):
                row[f"changes_{count}"]=totals["by_changes"].get(str(count),{}).get("plans",0)
            for endpoint in ("pickup","finish"):
                for k in ("n","mae_min","median_absolute_min","within_10_min"):
                    row[f"{endpoint}_{k}"]=totals[endpoint].get(k,"")
                match=paired_result.get(endpoint,{})
                row[f"paired_{endpoint}_n"]=match.get("current",{}).get("n","")
                for side in ("current","other"):
                    for k in ("mae_min","median_absolute_min"):
                        row[f"paired_{endpoint}_{side}_{k}"]=match.get(side,{}).get(k,"")
                for key,n in zip(("current_closer","other_closer","tie"),match.get("closer",[""]*3)):
                    row[f"paired_{endpoint}_{key}"]=n
            finish=paired_result.get("finish",{})
            for key,n in zip(("current_earlier","other_earlier","overlap"),finish.get("earlier_later_overlap",[""]*3)):
                row[f"paired_finish_{key}"]=n
            row["paired_mean_minutes_saved_by_current"]=finish.get("mean_minutes_saved","")
            yield row


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--requests",type=Path,default=ROOT/"docs/december-requests.csv")
    p.add_argument("--csv",type=Path,default=ROOT/"docs/december-cases.csv")
    p.add_argument("--provenance",type=Path,default=ROOT/"docs/december-inputs.json")
    p.add_argument("--runs",type=Path,help="Rebuild the CSV and input record instead of reading published scores")
    p.add_argument("--atlas",type=Path,default=ROOT)
    p.add_argument("--october",type=Path)
    p.add_argument("--december",type=Path)
    p.add_argument("--json",type=Path,help="Write all subgroup statistics to a new file")
    p.add_argument("--summary",type=Path,help="Write a compact aggregate CSV to a new file")
    args=p.parse_args()
    cases=requests(args.requests)
    if args.runs:
        if not args.october or not args.december:
            p.error("Rebuilding requires both passage index directories")
        replay(args,cases)
    with args.csv.open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    validate(rows,cases)
    result=summarise(rows)
    if args.summary:
        totals=list(aggregate_rows(result))
        with args.summary.open("x",encoding="utf8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=totals[0],lineterminator="\n")
            w.writeheader()
            w.writerows(totals)
    if args.json:
        with args.json.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,indent=2,sort_keys=True)
            f.write("\n")
    for name,g in result.items():
        print(name)
        for a,r in g["arms"].items():
            print(" ",a,"bus plans",r["plans"],"/",r["requests"],"pickups",r["pickup"]["n"],"finishes",r["finish"]["n"])
        for b,r in g["paired"].items():
            for e in ("pickup","finish"):
                s=r[e]
                if s["current"]["n"]:
                    print("  current vs",b,e,s["current"]["n"],"paired MAE",
                          s["current"]["mae_min"],s["other"]["mae_min"],"closer",s["closer"],
                          "earlier/later/overlap",s.get("earlier_later_overlap","-"))


if __name__=="__main__":
    main()
