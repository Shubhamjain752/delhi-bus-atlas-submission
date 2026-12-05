"""Recheck the walks on Raftaar's original bus choices, independently of bus times."""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from transit.walking import Walking


def point(value):
    return tuple(map(float, value.split(',')))


def assess(walk, a, b, limit, same_platform=False, *, nearest_only=False):
    if same_platform:
        return 'same platform', '0 m'
    if a == b:
        return 'ambiguous', 'shared coordinate'
    # Deliberately unbounded. A large mapped detour and no mapped path are
    # different reasons a passenger cannot make the requested transfer.
    first, last = walk._snap(a), walk._snap(b)
    if first is None or last is None:
        reason = 'no attachment'
    elif walk._component(first) != walk._component(last):
        reason = 'disconnected'
    else:
        reason = 'no directed route'
    path = None if nearest_only and reason != 'no directed route' else walk.route(a, b)
    if path:
        label = 'alternate' if path.get('alternate_snap') else 'mapped'
        if path['distance_m'] > limit:
            label = 'over limit'
        return label, f"{path['distance_m']} m"
    hint = None if nearest_only else walk.gap_estimate(a, b, limit)
    if hint:
        return 'estimate only', f"{hint['distance_m']} m, {reason}"
    return 'unavailable', reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transfer-walk-m', type=int, default=220,
                        help='Use 220 m to reproduce the original comparison')
    parser.add_argument('--nearest-only', action='store_true',
                        help='Reproduce original attachments without alternate approaches or distance hints')
    args = parser.parse_args()
    walk = Walking(ROOT/"data", use_crossing_access=True)
    with ZipFile(ROOT/"delhi_buses_static_gtfs_v1.zip") as feed, feed.open("stops.txt") as stream:
        stops = {s["stop_id"]: (float(s["stop_lat"]), float(s["stop_lon"]))
                 for s in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))}
    with (ROOT/"docs/joint-comparison.csv").open(encoding="utf8", newline="") as f:
        rows = {(r["id"], r["arm"]): r for r in csv.DictReader(f) if r["sample"] == "test"}
    counts = Counter()
    total = complete = with_estimates = two_changes = 0
    for (key, arm), row in rows.items():
        if arm != "raftaar" or not row["plan"] or rows[key, "joint_final"]["plan"]:
            continue
        legs = json.loads(row["instructions"])
        if len(legs) > 2:
            two_changes += 1
            continue
        total += 1
        segments = [('first', point(row['origin']), stops[legs[0]['board']], 1600, False)]
        if len(legs) == 2:
            s, t = legs[0]['alight'], legs[1]['board']
            segments.append(('change', stops[s], stops[t], args.transfer_walk_m, s == t))
        segments.append(('last', stops[legs[-1]['alight']], point(row['destination']), 1600, False))
        labels, details = set(), []
        for name, *segment in segments:
            label, detail = assess(walk, *segment, nearest_only=args.nearest_only)
            labels.add(label)
            counts[label] += 1
            details.append(f'{name} {label} ({detail})')
        allowed = {'same platform', 'mapped', 'alternate'}
        complete += labels <= allowed
        with_estimates += labels <= allowed | {'estimate only'}
        print(key, ' | '.join(details))
    print(f'Excluded {two_changes} original journeys with two changes.')
    print(f'Walks only, with 1,600 m at each end and {args.transfer_walk_m} m per change.')
    print(dict(sorted(counts.items())))
    print(f'All walks mapped within limits on {complete}/{total} original choices.')
    if not args.nearest_only:
        print(f'Including distance-only hints, {with_estimates}/{total}.')
    print('Bus feasibility was not retested.')


if __name__ == "__main__":
    main()
