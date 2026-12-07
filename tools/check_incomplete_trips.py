"""Inspect fallback advice for the remaining misses on the December comparison.

This follow-up cannot add a full plan or a simulated finish to the main test.
It records the public planner's stop advice offline, without live GPS.
"""
import argparse
import csv
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from transit.api import Planner, ist_departure


def describe(case,result):
    if result["journeys"]:
        raise ValueError("Expected a missing complete trip for "+case["id"])
    exit_hint = result.get("nearby_alighting_option")
    example = result.get("nearby_stop_service")
    if exit_hint:
        kind = "check_last_walk"
        plan = exit_hint["journey"]
    elif example:
        kind = "arrange_both_ends"
        plan = example
    else:
        kind = "no_stop_suggestion"
        plan = {}
    buses=[leg for leg in plan.get("legs",[]) if leg["mode"]=="bus"]
    return dict(id=case["id"],depart=case["depart"],result=kind,
                first_stop=buses[0]["from"]["name"] if buses else "",
                last_stop=buses[-1]["to"]["name"] if buses else "",
                routes=" | ".join(leg["route"] for leg in buses),
                assumed_ready_at=(example or {}).get("ready_at",""),
                first_gap_m=(example or {}).get("origin_gap_m",""),
                last_gap_m=(example or {}).get("destination_gap_m",
                              (exit_hint or {}).get("straight_line_distance_m","")))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--cases",type=Path,default=ROOT/"docs/december-incomplete.csv",
                   help="CSV listing request IDs to check")
    args=p.parse_args()
    with args.cases.open(encoding="utf-8-sig",newline="") as f:
        ids={r["id"] for r in csv.DictReader(f)}
    with (ROOT/"docs/december-requests.csv").open(encoding="utf8",newline="") as f:
        cases=[r for r in csv.DictReader(f) if r["sample"]=="fresh" and r["id"] in ids]
    if len(cases)!=len(ids) or not cases:
        raise ValueError("Unknown or missing request IDs")
    planner=Planner(ROOT,online=False)
    try:
        with args.output.open("x",encoding="utf8",newline="") as out:
            for i,case in enumerate(cases):
                result=planner.query(case["origin"],case["destination"],ist_departure(case["depart"]),
                                     limit=5,transfers=3,preference="balanced")
                row=describe(case,result)
                if not i:
                    writer=csv.DictWriter(out,list(row),lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
                out.flush()
                print(i+1,row["id"],row["result"],flush=True)
    finally:
        planner.close()


if __name__=="__main__":
    main()
