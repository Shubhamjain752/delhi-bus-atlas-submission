"""Check the 16 previously missing approaches and compare estimates with mapped walks."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import statistics

from tools.freeze_december_panel import FEED
from transit.router import Router, coords, _Query
from transit.walking import Walking, GAP_DETOUR_FACTOR, SPEED, project
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    with (ROOT/"docs"/name).open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    data = ROOT/"data"
    router = Router(ROOT/FEED, data, Walking(data,use_crossing_access=True), None)
    cases = {r["id"]:r for r in read("december-requests.csv")}
    results = []
    for item in read("first-bus-walks.csv"):
        case = cases[item["request"]]
        origin = router._place(case["origin"])
        dt = datetime.fromisoformat(case["depart"])
        stop = item["stop_id"]
        default = _Query(router,dt,{}).endpoint(origin,True)
        mapped = _Query(router,dt,dict(allow_estimated_walks=False)).endpoint(origin,True)
        hint = default[stop]
        assert stop not in mapped and hint["estimated"] and hint["geometry"] == []
        results.append(dict(request=item["request"],stop=item["stop"],stop_id=stop,
                            straight_m=hint["straight_line_m"],estimated_m=hint["distance_m"],
                            seconds=hint["seconds"],possible_barrier=hint["possible_barrier"]))
    with args.output.open("x",encoding="utf8",newline="") as fp:
        writer=csv.DictWriter(fp,fieldnames=results[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(len(results),"automatically timed approaches")
    # Hide the walking times of mapped transfers. This only checks the rule on
    # short known links. An unmapped crossing could be much harder to reach.
    diffs=[]
    for a,links in router.transfer_index.items():
        for b,seconds,estimated in links:
            if estimated:
                continue
            p,q=project([coords(router.stops[a]),coords(router.stops[b])])
            direct=float(np.linalg.norm(p-q))
            diffs.append(round(direct*GAP_DETOUR_FACTOR/SPEED)-seconds)
    print(len(diffs),"directed mapped transfers",sum(abs(x)<=60 for x in diffs),"within one minute")
    print("Mean absolute difference",statistics.mean(map(abs,diffs)),"seconds. Median signed difference",
          statistics.median(diffs),"seconds.")
    print("Under by over two minutes",sum(x < -120 for x in diffs))


if __name__ == "__main__":
    main()
