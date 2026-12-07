"""Diagnostic only: can Atlas find buses if every nearby pair is assumed walkable?

Run only on the 21 known misses. This deliberately ignores obstacles. Never
expose a path or use the output as a passenger recommendation or GPS score.
"""
import argparse
import csv
from datetime import datetime
from math import ceil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transit.endpoints import plan_with_stop_names
from transit.eta import EtaModel
from transit.router import Router, approximate_m


class DistanceOnly:
    def route(self, origin, destination, max_distance_m=None):
        distance = ceil(1.3 * approximate_m(origin, destination))
        if max_distance_m is not None and distance > max_distance_m:
            return None
        return dict(distance_m=distance, seconds=ceil(distance / 1.25), geometry=[],
                    source="Unrestricted distance assumption for an offline experiment",
                    estimated=True, warning="No access checks. Do not use for travel.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--requests", type=Path, default=ROOT/"docs/december-requests.csv")
    p.add_argument("--output", type=Path, default=ROOT/"docs/walk-assumption-check.csv")
    args = p.parse_args()
    with args.requests.open(encoding="utf8", newline="") as f:
        cases = [r for r in csv.DictReader(f) if r["sample"] == "diagnostic"]
    if len(cases) != 21 or len({r["id"] for r in cases}) != 21:
        raise ValueError("Expected the 21 original misses")
    data = ROOT / "data"
    model = EtaModel.load(data, include_forward=True)
    router = Router(ROOT/"delhi_buses_static_gtfs_v1.zip", data, DistanceOnly(), model)
    assert not router.transfer_index
    rows = []
    for case in cases:
        when = datetime.fromisoformat(case["depart"])
        row = {"id":case["id"]}
        for n in (1, 3):
            result = plan_with_stop_names(router, case["origin"],case["destination"],when,
                                          asof=when,eta=model,preference="balanced",limit=5,
                                          max_transfers=n,transfer_buffer_seconds=90)
            row[f"assumed_access_max_{n}_changes"] = int(bool(result["journeys"]))
        rows.append(row)
    with args.output.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for key in tuple(rows[0])[1:]:
        print(key, sum(r[key] for r in rows), "of", len(rows))


if __name__ == "__main__":
    main()
