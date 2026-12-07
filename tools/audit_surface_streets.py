"""Compare road-side assumptions on fixed walks. No bus routing or GPS is needed."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODES = {
    "arterial": {},
    "all_streets": {"strict_junctions": True},
    "ignore_sides": {"relax_sides": True},
}


def cases(repo, manifest):
    with (repo / "docs/joint-comparison.csv").open(encoding="utf8", newline="") as stream:
        rows = {(r["id"], r["arm"]): r for r in csv.DictReader(stream) if r["sample"] == "test"}
    with ZipFile(repo / "delhi_buses_static_gtfs_v1.zip") as feed, feed.open("stops.txt") as stream:
        stops = {
            s["stop_id"]: (float(s["stop_lat"]), float(s["stop_lon"]))
            for s in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
        }
    with manifest.open(encoding="utf8", newline="") as stream:
        for case in csv.DictReader(stream):
            key = case["id"]
            r = rows[key, "raftaar"]
            rides = json.loads(r["instructions"])
            if rows[key, "joint_final"]["plan"] or not r["plan"] or len(rides) > 2:
                raise ValueError(f"Unexpected original journey {key}")
            pins = [tuple(map(float, r[k].split(","))) for k in ("origin", "destination")]
            if case["leg"] == "first":
                yield case, pins[0], stops[rides[0]["board"]], 1600
            elif case["leg"] == "last":
                yield case, stops[rides[-1]["alight"]], pins[1], 1600
            elif case["leg"] == "change":
                yield case, stops[rides[0]["alight"]], stops[rides[1]["board"]], 400
            else:
                raise ValueError("Unknown leg")


def check_source(repo, cache):
    """Verify the custom PBF reader against every original edge and foot direction."""
    import sqlite3

    from tools.build_walk import blocked_node, foot_directions

    with np.load(repo / "data/walk.npz", allow_pickle=False) as data:
        coords = np.rint(data["coords"] * 1e7).astype("i4")
        edges = data["edges"]
        directions = data["directions"]
    table = np.load(cache / "coords.npy", mmap_mode="r")
    db = sqlite3.connect((cache / "streets.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    blocked = {i for i, t in db.execute("SELECT id,tags FROM nodes") if blocked_node(json.loads(t))}
    ix = 0
    for wid, t, blob in db.execute("SELECT id,tags,refs FROM ways ORDER BY id"):
        direction = foot_directions(json.loads(t))
        if not direction:
            continue
        refs = np.frombuffer(blob, dtype="<i4")
        for a, b in zip(refs, refs[1:]):
            if a < 0 or b < 0 or a == b or int(table[a, 0]) in blocked or int(table[b, 0]) in blocked:
                continue
            u, v = edges[ix]
            if (
                direction != directions[ix]
                or not np.array_equal(coords[u], table[a, 1:])
                or not np.array_equal(coords[v], table[b, 1:])
            ):
                raise ValueError(f"Source mismatch at edge {ix}, way {wid}")
            ix += 1
    db.close()
    if ix != len(edges):
        raise ValueError("Source edge count mismatch")
    print("Matched every original edge and foot direction", ix)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT, help="Delhi Bus Atlas checkout")
    parser.add_argument(
        "--pbf", type=Path, help="Pinned 1 November 2026 Northern Zone extract for a new cache"
    )
    parser.add_argument(
        "--cache", type=Path, required=True, help="Local directory for the derived street index"
    )
    parser.add_argument("--manifest", type=Path, default=ROOT / "docs/walking-surface-cases.csv")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.repo.resolve()))
    from surface_streets import extract, street_store
    from surface_streets.street_estimate import Streets

    marker = args.cache / "checked-source.txt"
    if not marker.is_file():
        if not args.pbf:
            parser.error("Supply --pbf on the first run")
        if (args.cache / "streets.sqlite").exists():
            parser.error("Use a fresh cache directory")
        extract.extract(args.pbf, args.cache)
        street_store.build(args.cache)
        check_source(args.repo, args.cache)
        marker.write_text(extract.SOURCE, encoding="ascii")
    if marker.read_text(encoding="ascii") != extract.SOURCE:
        raise ValueError("Use the original map extract")
    streets = Streets(args.repo / "data", args.cache)
    result = []
    for case, a, b, limit in cases(args.repo, args.manifest):
        row = dict(case, limit_m=limit)
        for mode, options in MODES.items():
            path = streets.trace(a, b, limit, **options)
            row[mode + "_total_m"] = path["distance_m"] if path else ""
            row[mode + "_uncertain_m"] = path["uncertain_metres"] if path else ""
            if mode == "arterial":
                row["arterial_ways"] = " ".join(map(str, path["uncertain_ways"])) if path else ""
                row["arterial_approaches_m"] = (
                    " ".join(str(p[1]) for p in path["approaches"]) if path else ""
                )
        result.append(row)
        print(case["id"], case["leg"], flush=True)
    with args.output.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(result[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)


if __name__ == "__main__":
    main()
