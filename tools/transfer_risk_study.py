"""Compare the December probability ranking with the previous release and two other planners.

Freeze choices before opening outcome indexes. The four diagnostic requests are
always reported separately. See docs/transfer-risk.md for inputs and limitations.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median
from types import SimpleNamespace

import numpy as np

from tools.connection_study import compact_card, record
from tools.freeze_december_panel import FEED, atlas_plan
from tools.pickup_comparison import ROOT, evidence_file
from transit.boarding_history import BoardingHistory
from transit.transfer_risk import assess

DOC = ROOT / "docs"
FIXTURES = {"order-012","order-042","order-048","order-069"}
DIGEST = "330602b2a5b5155043cdee09139f0a1df883e8904c771856296a38298b234817"
ARMS = ("old", "new", "raftaar", "promon")


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def cases(diagnostic):
    if diagnostic:
        return [r for r in read(DOC/"connection-follow-up.csv") if r["id"] in FIXTURES]
    path = DOC/"transfer-requests.csv"
    if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != DIGEST:
        raise ValueError("The reserved request list has changed")
    return read(path)


def lines(paths):
    for path in paths:
        with path.open(encoding="utf8") as f:
            for line in f:
                yield json.loads(line)


def freeze(args):
    """Replay the final ordering on the unmodified five choices from ae3dc0d."""
    requests = cases(args.diagnostic)
    rivals = {name: {r["case"]["id"]:r for r in lines([getattr(args,name)])}
              for name in ARMS[2:]}
    with np.load(ROOT/"data/boarding-history.npz",allow_pickle=False) as archive:
        history = BoardingHistory(archive)
    lookup = {r["id"]:r for r in requests}
    results = {}
    for row in lines(args.cards):
        case = row["case"]
        key = case["id"]
        if case != lookup[key]:
            raise ValueError(key)
        t = datetime.fromisoformat(case["depart"])
        days,cut = history.dates(t.date(),t.date())
        context = SimpleNamespace(history=history,days=days,cut=cut)
        cards = row["cards"]
        original = cards[0] if cards else {}
        if any(j.get("transfer_risk") for j in cards):
            raise ValueError("Expected choices from the previous version")
        updated = assess(cards,context,90,rank=True)
        entries = []
        for arm,card in (("old",original),("new",updated[0] if updated else {})):
            detail = compact_card(card)
            # Apply the same probability diagnostic to the old recommendation.
            # The original planner did not use it when choosing that journey.
            detail["risk"] = card.get("transfer_risk") or []
            detail["switched"] = int(bool(updated and updated[0] is not original))
            entries.append([key,arm,atlas_plan(card,t),detail])
        for arm in ARMS[2:]:
            competitor = rivals[arm][key]
            if competitor["case"] != case:
                raise ValueError(f"Different request for {arm} {key}")
            entries.append([key,arm,competitor["plan"],{}])
        if key in results and results[key] != entries:
            raise ValueError(f"Conflicting baseline captures for {key}")
        results[key] = entries
    if set(results) != set(lookup):
        raise ValueError(f"Missing {len(set(lookup)-set(results))} cases")
    raw = b"".join((json.dumps(entry,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
                  for key in lookup for entry in results[key])
    with args.output.open("xb") as f:
        f.write(gzip.compress(raw,mtime=0))
    print("Frozen",len(results),"requests",hashlib.sha256(raw).hexdigest())


def forecasts(path, requests):
    with gzip.open(path,"rt",encoding="utf8") as f:
        rows = [json.loads(line) for line in f]
    if [(r[0],r[1]) for r in rows] != [(c["id"],a) for c in requests for a in ARMS]:
        raise ValueError("Need one prediction per request and planner, in order")
    return {(key,arm):(plan,card) for key,arm,plan,card in rows}


def score(args):
    from tools.score_heldout_journeys import Router, branch_checker, observation_keys, read_visits
    requests = cases(args.diagnostic)
    saved = forecasts(args.saved,requests)
    router = Router(ROOT/FEED,ROOT/"data",None,None)
    rows = {}
    for day in sorted({r["depart"][:10] for r in requests}):
        selected = [r for r in requests if r["depart"].startswith(day)]
        folder = {"10":args.october,"11":args.november,"12":args.december}[day[5:7]]
        index,end = evidence_file(folder,day,selected)
        plans = [saved[r["id"],a][0] for r in selected for a in ARMS]
        visits = read_visits(index,{k for p in plans if p for leg in p["legs"] for k in observation_keys(leg)})
        check = branch_checker(router,datetime.fromisoformat(day).date())
        for c in selected:
            for a in ARMS:
                plan,card = saved[c["id"],a]
                r = record(c,a,plan,card,visits,end,check)
                risk = next(iter(card.get("risk",[])),{})
                for field in ("on_time_days","checked_days","eligible_days","probability"):
                    r[field] = risk.get(field)
                r["switched"] = card.get("switched","")
                rows[c["id"],a] = r
        print("Checked",day,flush=True)
    with args.output.open("x",encoding="utf8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(next(iter(rows.values()))),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[k] for k in saved)


def change(row):
    if row["found"] == "0":
        return "no plan"
    if row["changes"] == "0":
        return "direct"
    return (row["change_deadlines"].split() or ["unknown"])[0]


def calibration(rows):
    known = [(float(r["probability"]),int(change(r)=="in_time")) for r in rows
             if r.get("probability") not in (None,"") and change(r) in ("in_time","late")]
    if not known:
        return {}
    return dict(n=len(known), predicted=mean(p for p,y in known), observed=mean(y for p,y in known),
                brier=mean((p-y)**2 for p,y in known),
                always_in_time=mean((1-y)**2 for p,y in known))


def paired(rows, arms, field):
    comparisons=[]
    for group in rows.values():
        if all(group[a][field] != "" for a in arms):
            comparisons.append([abs(float(group[a][field]))/60 for a in arms])
    result = dict(n=len(comparisons))
    if comparisons:
        result["mae_minutes"] = dict(zip(arms,[round(mean(col),2) for col in zip(*comparisons)]))
        result["median_minutes"] = dict(zip(arms,[round(median(col),2) for col in zip(*comparisons)]))
        if len(arms)==2:
            result["first_closer_tied_second_closer"] = [sum(op(x,y) for x,y in comparisons)
                for op in (float.__lt__,float.__eq__,float.__gt__)]
    return result


def summary(path, diagnostic=False):
    data = read(path)
    if [(r["id"],r["planner"]) for r in data] != [(c["id"],a) for c in cases(diagnostic) for a in ARMS]:
        raise ValueError("Missing or duplicate result")
    rows={}
    for r in data:
        rows.setdefault(r["id"],{})[r["planner"]]=r
    print("Requests",len(rows))
    print("Changed first choice",sum(g["new"]["switched"]=="1" for g in rows.values()))
    for a in ARMS:
        arm=[g[a] for g in rows.values()]
        print(a,"plans / pickups / finishes",sum(int(r["found"]) for r in arm),
              sum(r["pickup_error_s"]!="" for r in arm),sum(r["finish_error_s"]!="" for r in arm))
        if a in ("old","new"):
            print("First change",dict(Counter(map(change,arm))))
            print("Readiness probabilities",calibration(arm))
    print("First change before and after",Counter((change(g["old"]),change(g["new"])) for g in rows.values()))
    for field in ("pickup_error_s","finish_error_s"):
        for arms in (("new","raftaar","promon"),("new","old"),("new","raftaar"),("new","promon")):
            print(field,paired(rows,arms,field))
        for name,predicate in [("after midnight",lambda d:int(d[11:13])<4),("later dates",lambda d:d[5:7]!="10"),
                               ("changed choices",None)]:
            subset={k:g for k,g in rows.items() if (predicate(g["new"]["depart"]) if predicate else g["new"]["switched"]=="1")}
            print(name,len(subset),paired(subset,("new","raftaar","promon") if predicate else ("new","old"),field))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    f=sub.add_parser("freeze")
    f.add_argument("--cards",type=Path,nargs="+",required=True)
    for a in ARMS[2:]:
        f.add_argument("--"+a,type=Path,required=True)
    s=sub.add_parser("score")
    s.add_argument("--saved",type=Path,required=True)
    for name in ("october","november","december"):
        s.add_argument("--"+name,type=Path,required=True)
    for p in (s,f):
        p.add_argument("output",type=Path)
    sub.add_parser("summary").add_argument("results",type=Path)
    parser.add_argument("--diagnostic",action="store_true")
    args=parser.parse_args()
    if args.command=="summary":
        summary(args.results,args.diagnostic)
    else:
        {"freeze":freeze,"score":score}[args.command](args)


if __name__=="__main__":
    main()
