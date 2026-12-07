"""Audit October coverage. Only aggregate counts and errors go to stdout.

With no arguments this reads the published Atlas CSV. The optional sensitivity
checks use frozen Atlas plans and the seven original continuous-track indexes.
See docs/promon-verification-audit.md for the assumptions and exact commands.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def panel(path, *, public):
    with path.open(encoding="utf-8-sig") as src:
        rows = list(csv.DictReader(src)) if public else [json.loads(line) for line in src]
    rows = [r for r in rows if r["cohort"] == "october"]
    by_pair = {int(r["pair"]): r for r in rows}
    if len(rows) != 600 or set(by_pair) != set(range(600)):
        raise ValueError("Need exactly one October row per request")
    return by_pair


def routes(leg):
    return sorted({str(leg["route_id"]), *(r["route_id"] for r in leg["boarding_routes"]),
                   *leg.get("exit_by_route", {})})


def by_day(rows):
    groups = defaultdict(list)
    for row in rows.values():
        groups[row["depart"][:10]].append(row)
    return groups


def stamp(value):
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("The October replay needs timestamps with an offset")
    return int(instant.timestamp())


def leg_options(leg):
    for rid in routes(leg):
        alt = leg.get("exit_by_route", {}).get(rid, {})
        yield (rid, leg["from_id"], alt.get("alight", leg["to_id"])), alt.get("walk")


def requested(rows):
    keys = defaultdict(set)
    for row in rows:
        for leg in row.get("legs", []):
            for (rid, board, end), _ in leg_options(leg):
                keys[rid].add((board, end))
    return keys


def replay(row, events):
    """Never skip a first pickup just because its exit is missing."""
    if not row["options"]:
        return "no_plan", None, ""
    start = stamp(row["depart"])
    end = min(start + 4 * 3600, stamp(row["depart"][:10] + "T23:59:59+05:30"))
    ready = start + row["access_walk_seconds"]
    inferred = False
    walks = row.get("transfer_walks")
    if walks is None:
        # The original ledger stored one total and allowed at most one change.
        walks = [row.get("transfer_walk_seconds", 0)] if len(row["legs"]) == 2 else []
    if len(walks) != len(row["legs"])-1 or any(w < 0 for w in walks):
        raise ValueError("Need a separate walk for every change")
    for i, leg in enumerate(row["legs"]):
        if i:
            ready += walks[i-1] + 90
        first = None
        for key, walk in leg_options(leg):
            for event in events.get(key, ()):
                if ready <= event[0] <= end and (first is None or event[0] < first[0]):
                    first = event
                    last_walk = row["egress_walk_seconds"] if walk is None else walk
        if first is None:
            return "missing_pickup", None, ""
        _, leave, used_inference = first
        if leave is None or leave > end:
            return "missing_exit", None, ""
        ready = leave
        inferred |= used_inference
    error = stamp(row["arrival"]) - (ready + last_walk)
    evidence = "inferred_stop" if inferred else "all_in_area"
    return "complete", error, evidence


def stats(results, rows, strict):
    scored = {k for k, v in results.items() if v[0] == "complete"}
    errors = [abs(results[k][1]) / 60 for k in scored]
    return {
        "status": dict(Counter(v[0] for v in results.values())),
        "direct_complete": sum(rows[k]["transfers"] == 0 for k in scored),
        "new_vs_strict": len(scored - strict),
        "lost_vs_strict": len((strict & results.keys()) - scored),
        "evidence": dict(Counter(results[k][2] for k in scored)),
        "mae_min_on_own_completions": round(mean(errors), 2) if errors else None,
    }


def public_results(rows):
    status = Counter(r["gps_status"] for r in rows.values())
    direct = [r for r in rows.values() if r["transfers"] == "0"]
    errors = [abs(float(r["strict_error_seconds"])) / 60 for r in rows.values() if r["gps_status"] == "complete"]
    return {
        "requests": len(rows), "strict": dict(status), "direct": len(direct),
        "direct_complete": sum(r["gps_status"] == "complete" for r in direct),
        "one_transfer": sum(r["transfers"] == "1" for r in rows.values()),
        "mae_min": round(mean(errors), 2), "within_ten": sum(e <= 10 for e in errors),
    }


def check_rows(public, rows):
    for k, row in rows.items():
        ref = public[k]
        for field in ("depart", "origin_coord", "destination_coord", "options", "arrival"):
            if str(row.get(field, "")) != ref[field]:
                raise ValueError(f"Different {field} for request {k}")
        legs = row.get("legs", [])
        platforms = " | ".join(f"{leg['from_id']} to {leg['to_id']}" for leg in legs)
        lines = " | ".join("/".join(r["route"] for r in leg["boarding_routes"]) or leg["route"]
                           for leg in legs)
        if (platforms != ref["platforms"] or lines != ref["lines"]
                or (legs[-1].get("exit_by_route", {}) if legs else {}) != json.loads(ref["exit_by_route"])):
            raise ValueError(f"Different plan for request {k}")


def outcome_details(path, public):
    with path.open(encoding="utf-8") as src:
        rows = [json.loads(line) for line in src]
    if len(rows) != 600 or {r["id"] for r in rows} != set(public):
        raise ValueError("Outcomes must cover the entire October panel exactly once")
    details = defaultdict(Counter)
    for row in rows:
        ref = public[row["id"]]
        if row["depart"] != ref["depart"]:
            raise ValueError("Outcome has a different request clock")
        for mode in ("results", "trace_resolved_results"):
            result = row[mode][0] if row[mode] else {"status": "no_plan", "legs": []}
            if mode == "results" and result["status"] != ref["gps_status"]:
                raise ValueError("Outcome disagrees with the published result")
            details[mode][f"{result['status']}_leg{len(result['legs'])}"] += 1
    return dict(details)


def schedule_paths():
    """Prefer a FULL pattern, then the most trips, then lexical stop order.

    The same ranking and Delhi distance scales appear in tsh.common.patterns.
    Exclude a repeated stop from interpolation because the index has no sequence.
    """
    import math
    from transit.schedule import cache_schedule

    cache = cache_schedule(ROOT / "delhi_buses_static_gtfs_v1.zip", ROOT / "data")
    grouped = defaultdict(Counter)
    full = set()
    with closing(sqlite3.connect(cache.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        raw = db.execute("SELECT value FROM metadata WHERE name = 'stops'").fetchone()[0]
        coords = {sid: (lat, lon) for sid, _, lat, lon in json.loads(raw)}
        for route, sequence, trips in db.execute("SELECT route, stops, trips FROM patterns"):
            sig = ",".join(json.loads(sequence))
            runs = json.loads(trips)
            grouped[route][sig] += len(runs)
            if any("_FULL_" in tid for _, tid in runs):
                full.add((route, sig))
    paths = {}
    for rid, counts in grouped.items():
        sig = min(counts, key=lambda s: ((rid, s) not in full, -counts[s], s))
        stops = sig.split(",")
        cumulative = [0.]
        for a, b in zip(stops, stops[1:]):
            y, x = coords[a]
            yy, xx = coords[b]
            distance = math.hypot((yy-y) * 110540, (xx-x) * 111320 * math.cos(math.radians(28.6)))
            cumulative.append(cumulative[-1] + distance)
        occurrences = Counter(stops)
        unique = {sid: k for k, sid in enumerate(stops) if occurrences[sid] == 1}
        paths[rid] = (unique, cumulative)
    return paths


def atlas_events(path, wanted, paths):
    """Treat the first fix in the stop area as a point estimate of entry.

    This sensitivity gives a point time to an entry even without an approach.
    It takes the first such entry on any offered line and demands a later entry
    on the same track. It does not search for a later, easier-to-follow bus.
    """
    import numpy as np
    with np.load(path, allow_pickle=False) as index:
        route = index["route"]
        keep = np.flatnonzero(np.isin(route, [int(r) for r in wanted]))
        route = route[keep]
        track, stop, time = (index[k][keep] for k in ("track", "stop", "upper"))
    # Work backwards so each pickup has the next same-track exit, if any.
    # Inferred pickups must never displace witnessed pickups in the first
    # two sensitivities. Track numbers are unique across routes within a day.
    order = np.lexsort((time, track))
    observed, exits, both = (defaultdict(list) for _ in range(3))
    exact_end, any_end = {}, {}
    offsets = {}
    for rid, pairs in wanted.items():
        positions, dist = paths.get(rid, ({}, []))
        needed = {s for pair in pairs for s in pair}
        offsets[rid] = ({s: dist[i] for s, i in positions.items()},
                        [(s, dist[positions[s]]) for s in sorted(needed & positions.keys())])

    def add(rid, sid, t, inferred):
        for board, alight in wanted[rid]:
            if board != sid:
                continue
            key = rid, board, alight
            leave, estimated = any_end.get(alight, (None, False))
            both[key].append((t, leave, inferred or estimated))
            if not inferred:
                observed[key].append((t, exact_end.get(alight), False))
                exits[key].append((t, leave, estimated))
        any_end[sid] = (t, inferred)
        if not inferred:
            exact_end[sid] = t

    prior = None
    for j in reversed(order):
        if track[j] != prior:
            exact_end.clear()
            any_end.clear()
            after = None
            prior = track[j]
        rid, sid, t = str(int(route[j])), str(int(stop[j])), int(time[j])
        positions, needed = offsets[rid]
        before = positions.get(sid)
        # Infer only between adjacent entries on this same track. Never
        # extend past a terminal or join tracks across a gap.
        if before is not None and after is not None and after > before:
            between = sorted(((x, s) for s, x in needed if before < x < after), reverse=True)
            for x, s in between:
                add(rid, s, t + (next_time - t) * (x - before) / (after - before), True)
        add(rid, sid, t, False)
        after, next_time = before, t
    return {"point": observed, "infer_exit": exits, "infer_both": both}


def point_check(directory, plans):
    results = defaultdict(dict)
    paths = schedule_paths()
    for day, rows in by_day(plans).items():
        variants = atlas_events(directory / f"{day}.npz", requested(rows), paths)
        for name, events in variants.items():
            for row in rows:
                results[name][int(row["pair"])] = replay(row, events)
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path, default=ROOT / "docs/promon-joint.csv")
    p.add_argument("--outcomes", type=Path, help="Frozen strict and branch-resolved October outcomes")
    p.add_argument("--forecasts", type=Path, help="Frozen October Atlas plans")
    p.add_argument("--passages", type=Path, help="Directory of seven private daily Atlas indexes")
    args = p.parse_args()
    if bool(args.forecasts) != bool(args.passages):
        p.error("Supply both --forecasts and --passages to repeat the same-track checks")
    public = panel(args.csv, public=True)
    result = {"published_atlas": public_results(public)}
    if args.outcomes:
        result["by_leg"] = outcome_details(args.outcomes, public)
    if args.passages:
        plans = panel(args.forecasts, public=False)
        check_rows(public, plans)
        strict = {k for k, r in public.items() if r["gps_status"] == "complete"}
        result["same_tracks"] = {k: stats(v, plans, strict)
                                 for k, v in point_check(args.passages, plans).items()}
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
