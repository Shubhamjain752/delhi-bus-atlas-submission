"""Re-run the revised Atlas on the earlier 600 reconstructed October requests.

Keep the ledger private. Publish route numbers, platform IDs, aggregate status
and simulated times only. No Promon forecasts are imputed in this experiment.
"""
import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.freeze_december_panel import FEED, build, dumps, digest


def requests():
    with (ROOT / "docs/promon-joint.csv").open(encoding="utf8", newline="") as f:
        cases = [dict(pair=r["pair"], depart=r["depart"], origin=r["origin_coord"],
                      destination=r["destination_coord"], sample="historical")
                 for r in csv.DictReader(f) if r["cohort"] == "october"]
    if len(cases) != 600 or len({r["pair"] for r in cases}) != 600:
        raise ValueError("Expected the 600 distinct replay inputs")
    return cases


def forecast(args):
    cases = requests()
    meta, predict = build("current", args.atlas, args.atlas / FEED, {})
    meta.update(requests=hashlib.sha256(dumps(cases).encode()).hexdigest(),
                feed=digest(args.atlas / FEED), live=False)
    manifest = args.ledger.with_suffix(".inputs.json")
    if manifest.exists():
        if json.loads(manifest.read_bytes()) != meta:
            raise ValueError("Model or request list changed")
    elif args.ledger.exists():
        raise ValueError("Missing ledger provenance")
    else:
        manifest.write_text(dumps(meta), encoding="utf8")
    old = [json.loads(s) for s in args.ledger.read_bytes().splitlines()] if args.ledger.exists() else []
    if len(old)>len(cases) or any(any(a.get(k)!=v for k,v in b.items()) for a,b in zip(old,cases)):
        raise ValueError("Ledger prefix does not match")
    with args.ledger.open("a", encoding="utf8", newline="\n") as out:
        for i,case in enumerate(cases[len(old):],len(old)+1):
            result = predict(case, datetime.fromisoformat(case["depart"]))
            out.write(dumps(dict(case,**result))+"\n")
            out.flush()
            if i==1 or i%10==0:
                print(i, datetime.now().isoformat(timespec="seconds"),flush=True)


def score(args):
    from tools.score_heldout_journeys import Router,branch_checker,observation_keys,read_visits,follow
    from tools.december_panel import score_one
    rows = [json.loads(s) for s in args.ledger.read_bytes().splitlines()]
    if len(rows)!=600 or any(any(a.get(k)!=v for k,v in b.items()) for a,b in zip(rows,requests())):
        raise ValueError("Finish freezing all predictions before scoring")
    router=Router(args.atlas/FEED,args.atlas/"data",None,None)
    results=[]
    for day in sorted({r["depart"][:10] for r in rows}):
        batch=[r for r in rows if r["depart"][:10]==day]
        wanted={k for r in batch if r["plan"] for l in r["plan"]["legs"] for k in observation_keys(l)}
        visits=read_visits(args.passages/(day+".npz"),wanted)
        check=branch_checker(router,datetime.fromisoformat(day).date())
        for r in batch:
            j=r["plan"]
            depart=datetime.fromisoformat(r["depart"])
            start=int(depart.timestamp())
            end=int((depart.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)).timestamp())-1
            raw=follow(j,visits,start,min(start+14400,end),check,90) if j else {}
            checked=score_one(dict(depart=r["depart"]),"current",j,visits,end,check)
            def clock(offset):
                return "" if offset == "" else (depart + timedelta(seconds=offset)).isoformat()

            def finish(key):
                return clock(raw[key]-start) if key in raw else ""

            results.append(dict(pair=r["pair"],depart=r["depart"],changes=checked["changes"],
                walk_seconds=j["walk_seconds"] if j else "",
                predicted_pickup=clock(checked["pickup_prediction_s"]),
                pickup_from=clock(checked["pickup_lo"]),pickup_until=clock(checked["pickup_hi"]),
                simulated_finish_from=finish("arrival_lower"),simulated_finish_until=finish("arrival_upper"),
                routes=" | ".join(l["route"] for l in j["legs"]) if j else "",
                platforms=" | ".join(l["board"]+" to "+l["alight"] for l in j["legs"]) if j else "",
                arrival=checked["forecast"],gps_status=raw.get("status","no_bus_plan"),
                strict_error_seconds=raw.get("forecast_error_seconds",""),
                deadline_status=checked["status"],deadline_error_seconds=checked["finish_error_s"],
                pickup_error_seconds=checked["pickup_error_s"]))
    with args.csv.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(results,key=lambda row:int(row["pair"])))
    print("Ledger SHA256",digest(args.ledger))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["forecast","score"])
    p.add_argument("ledger",type=Path)
    p.add_argument("--atlas",type=Path,default=ROOT)
    p.add_argument("--passages",type=Path)
    p.add_argument("--csv",type=Path)
    a=p.parse_args()
    a.atlas=a.atlas.resolve()
    if a.action=="score" and not (a.passages and a.csv):
        p.error("Scoring needs --passages and a new --csv filename")
    (forecast if a.action=="forecast" else score)(a)
