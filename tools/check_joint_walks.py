"""Check whether Atlas can map the walks on journeys only Raftaar returned."""
import csv
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transit.walking import Walking
from transit.router import Router, _Query


def main():
    walk = Walking(ROOT/"data", use_crossing_access=True)
    router = Router(ROOT/"delhi_buses_static_gtfs_v1.zip", ROOT/"data", walk, None)
    stops = router.stops
    with (ROOT/"docs/joint-comparison.csv").open(encoding="utf8", newline="") as f:
        rows = {(r["id"], r["arm"]): r for r in csv.DictReader(f) if r["sample"] == "test"}
    for (key, arm), row in rows.items():
        if arm != "raftaar" or not row["plan"] or rows[key, "joint_final"]["plan"]:
            continue
        legs = json.loads(row["instructions"])
        if len(legs) > 2:
            print(key, "two changes")
            continue
        query = _Query(router, datetime.fromisoformat(row["depart"]), dict(max_walk_m=1600))
        origin, destination = (router._place(row[k]) for k in ("origin", "destination"))
        segments = [(origin, stops[legs[0]["board"]], 1600),
                    (stops[legs[-1]["alight"]], destination, 1600)]
        if len(legs) == 2:
            segments.append((stops[legs[0]["alight"]], stops[legs[1]["board"]], 220))
        result = []
        for a,b,limit in segments:
            path = query.walk(a,b)
            if not path:
                result.append("unavailable")
            else:
                result.append(("over_limit_" if path["distance_m"] > limit else "") + str(path["distance_m"]))
        print(key, *result)


if __name__ == "__main__":
    main()
