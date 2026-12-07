"""Secondary October replay with estimated stop passages. Keeps strict results separate."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.promon_verification_audit import point_check


def cases(ledger):
    if ledger:
        rows=[json.loads(s) for s in ledger.read_bytes().splitlines()]
        if len(rows)!=600 or {int(r["pair"]) for r in rows}!=set(range(600)):
            raise ValueError("Expected the revised Atlas ledger on 600 requests")
        return [(r["pair"],"current",r["depart"],r["plan"]) for r in rows]
    with (ROOT/"docs/december-cases.csv").open(encoding="utf8",newline="") as f:
        rows=[(r["id"],r["arm"],r["depart"],json.loads(r["plan"] or "null"))
              for r in csv.DictReader(f) if r["sample"]=="fresh" and r["depart"].startswith("2026-10-")]
    if len(rows)!=168*4 or len({(r[0],r[1]) for r in rows})!=len(rows):
        raise ValueError("Expected the October part of the registered comparison")
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("passages",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--ledger",type=Path,help="Use the 600-request Atlas repeat instead of the new pairs")
    args=p.parse_args()
    inputs=cases(args.ledger)
    plans={}
    for i,(_,_,depart,plan) in enumerate(inputs):
        row=dict(plan or {}, pair=i,depart=depart,options=int(bool(plan)))
        row["legs"]=[dict(l,from_id=l["board"],to_id=l["alight"]) for l in row.get("legs",[])]
        plans[i]=row
    outcomes=point_check(args.passages,plans)
    with args.output.open("x",encoding="utf8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["id","planner","rule","outcome","evidence","error_seconds"])
        for i,(key,arm,_,_) in enumerate(inputs):
            for rule,results in outcomes.items():
                status,error,evidence=results[i]
                w.writerow([key,arm,rule,status,evidence,"" if error is None else round(error,3)])


if __name__=="__main__":
    main()
