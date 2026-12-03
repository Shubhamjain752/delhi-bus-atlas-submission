"""Reconstruct Promon's held-out request membership using only its public static route search."""
import argparse
from array import array
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

import numpy as np
import pandas as pd


def representative_patterns(feed, stops):
    """Same FULL, frequency, and lexical signature tie-break as tsh.common.patterns."""
    with feed.open("trips.txt") as raw:
        trips = {r["trip_id"]: r["route_id"] for r in csv.DictReader(io.TextIOWrapper(raw))}
    ids = {sid: i for i, sid in enumerate(stops)}
    calls = defaultdict(lambda: array("i"))
    with feed.open("stop_times.txt") as raw:
        rows = csv.reader(io.TextIOWrapper(raw))
        header = next(rows)
        t, s, k = (header.index(key) for key in ("trip_id", "stop_id", "stop_sequence"))
        for row in rows:
            idx = ids.setdefault(row[s], len(ids))
            calls[row[t]].extend((int(row[k]), idx))
    by_index = list(ids)
    counts, full = defaultdict(Counter), set()
    for trip, values in calls.items():
        route = trips.get(trip)
        if route is None:
            continue
        it = iter(values)
        signature = ",".join(by_index[idx] for _, idx in sorted(zip(it, it)))
        counts[route][signature] += 1
        if "_FULL_" in trip:
            full.add((route, signature))
    return {route: [s for s in min(sigs, key=lambda s: ((route, s) not in full, -sigs[s], s)).split(",")
                    if s in stops] for route, sigs in counts.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--promon", type=Path, required=True, help="Promon checkout at 7bf81e2")
    p.add_argument("--gtfs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--audit", type=Path, required=True)
    args = p.parse_args()
    with args.gtfs.open("rb") as feed:
        checksum = hashlib.file_digest(feed, "sha256").hexdigest()
    if checksum != "8eb05d9c21e7a6b42d7b49de45cb095b70ddee5b8f7716859330c9784c322f05":
        p.error("The published cohort requires the official Delhi v32 feed in its original row order")
    sys.path.insert(0, str(args.promon / "src"))
    from tsh import common
    from tsh.planner import Planner

    with zipfile.ZipFile(args.gtfs) as feed:
        with feed.open("stops.txt") as raw:
            stops = pd.read_csv(raw, dtype={"stop_id": str})
        ids = stops.stop_id.to_numpy()
        xy = stops[["stop_lat", "stop_lon"]].to_numpy()
        by_stop = dict(zip(ids, xy))
        patterns = representative_patterns(feed, by_stop)
    planner = Planner.__new__(Planner)
    planner.stop_ids, planner.stop_xy, planner.seq_stop = ids, xy, patterns
    planner.serving = defaultdict(list)
    planner.tt = SimpleNamespace(cum={})
    for route, seq in patterns.items():
        points = np.array([by_stop[s] for s in seq])
        legs = common.dist_m(points[:-1, 0], points[:-1, 1], points[1:, 0], points[1:, 1])
        planner.tt.cum[route] = np.r_[0.0, np.cumsum(legs)]
        for k, stop in enumerate(seq):
            planner.serving[stop].append((route, k))
    planner._neighbors()
    print("Promon static topology ready", len(patterns), "routes", flush=True)
    rng = np.random.default_rng(2026)
    cases, audit = [], []
    for draw in range(1, 3001):
        a, b = rng.integers(len(xy), size=2)
        km = float(common.dist_m(*xy[a], *xy[b])) / 1000
        if not 3 <= km <= 15:
            continue
        day = common.TEST_DAYS[int(rng.integers(len(common.TEST_DAYS)))]
        depart = datetime(day.year, day.month, day.day, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        depart += timedelta(seconds=int(rng.integers(7 * 3600, 21 * 3600)))
        candidates, _, _ = planner._candidates(*xy[a], *xy[b])
        audit.append(dict(draw=draw, candidate_count=len(candidates), pair=len(cases) if candidates else None))
        if not candidates:
            continue
        cases.append(dict(cohort="october", pair=len(cases), draw=draw, depart=depart.isoformat(),
                          origin=stops.stop_name.iat[a], destination=stops.stop_name.iat[b],
                          origin_coord=",".join(map(str, xy[a])), destination_coord=",".join(map(str, xy[b]))))
        if len(cases) == 600:
            break
    assert len(cases) == 600
    for path, rows in ((args.output, cases), (args.audit, audit)):
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(cases), "accepted,", len(audit), "eligible,", draw, "raw draws", flush=True)


if __name__ == "__main__":
    main()
