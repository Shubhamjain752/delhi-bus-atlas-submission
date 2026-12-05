"""Freeze Atlas passenger recommendations before a separate GPS outcome replay."""
import argparse
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import sqlite3
import sys
import time

import numpy as np
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))
SEED = 20261201
BANDS = ["01:15", "07:45", "09:45", "13:15", "17:30", "19:30"]
EXAMPLES = [
    ("Adhchini to T.B. Hospital", "2383", "2386"),
    ("Kashmere Gate to Nehru Place", "28.668198,77.229219", "28.5487,77.256981"),
    ("Vivek Vihar to Rajiv Chowk", "Girls School Vivek Vihar", "Rajiv Chowk Metro Station"),
    ("AIIMS to Lajpat Nagar", "28.568914,77.213693", "28.566610,77.246373"),
    ("Rohini to Azadpur", "28.71815,77.06380", "28.70700,77.17890"),
    ("Punjabi Bagh to Wazirpur", "28.675481,77.140464", "28.691712,77.153437"),
]


def cohort(data, seed=SEED):
    """Draw from static timetable and map only; one named and six drawn cases per band."""
    rng = random.Random(seed)
    with sqlite3.connect(next(data.glob("router-v2-sha256-*.sqlite"))) as db:
        stops = json.loads(dict(db.execute("SELECT * FROM metadata"))["stops"])
        patterns = sorted(set(tuple(json.loads(s)) for (s,) in db.execute("SELECT stops FROM patterns")))
    locations = {str(i): (lat, lon) for i, _, lat, lon in stops}
    ids = sorted({s for pattern in patterns for s in pattern if s in locations})
    patterns = [p for p in patterns if len(p) >= 8 and all(s in locations for s in p)]
    scale = np.array([111195., 111195. * math.cos(math.radians(28.6))])
    with np.load(data / "walk.npz") as graph:
        nodes = graph["coords"].astype(float)
    tree = cKDTree(nodes * scale)

    def point(stop):
        # A real mapped node, typically a short walk from a named platform.
        angle, metres = rng.random() * 2 * math.pi, rng.uniform(65, 180)
        target = np.array(locations[stop]) * scale + metres * np.array([math.cos(angle), math.sin(angle)])
        _, i = tree.query(target)
        return ",".join(f"{c:.6f}" for c in nodes[i])

    def draw(kind):
        while True:
            if kind == "same_line_corridor":
                pattern = rng.choice(patterns)
                i, j = sorted(rng.sample(range(len(pattern)), 2))
                a, b = pattern[i], pattern[j]
            else:
                a, b = rng.sample(ids, 2)
            distance = np.linalg.norm((np.array(locations[a]) - locations[b]) * scale)
            if 3000 <= distance <= 15000:
                return point(a), point(b)

    cases = []
    for day in range(25, 32):
        for band, hhmm in enumerate(BANDS):
            for member in range(7):
                moment = datetime.fromisoformat(f"2026-10-{day}T{hhmm}").replace(tzinfo=IST)
                if member == 0:
                    title, origin, dest = EXAMPLES[band]
                    kind = "fixed_corridor"
                else:
                    title = None
                    kind = "same_line_corridor" if member <= 3 else "random_city_pair"
                    origin, dest = draw(kind)
                    moment += timedelta(minutes=rng.randint(-12, 12))
                cases.append(dict(id=f"{day}-{band}-{member}", band=hhmm, kind=kind, title=title,
                                  origin=origin, destination=dest, depart=moment.isoformat()))
    return cases


def compact(journey):
    fields = ("arrival", "duration_seconds", "access_walk_seconds", "transfer_walk_seconds",
              "egress_walk_seconds", "walk_seconds", "wait_seconds", "ride_seconds")
    row = {k: journey[k] for k in fields}
    if journey.get("reliability"):
        row["reliability"] = journey["reliability"]
    row["legs"] = [dict(route_id=l["route_id"], route=l["route"], board=l["from"]["id"],
                        alight=l["to"]["id"], board_name=l["from"]["name"], alight_name=l["to"]["name"],
                        departure=l["departure"], arrival=l["arrival"], source=l["source"],
                        stop_ids=[s["id"] for s in l["stops"]],
                        **{key: l[key] for key in ("boarding_routes", "boarding_estimate") if l.get(key)})
                   for l in journey["legs"] if l["mode"] == "bus"]
    if len(row["legs"]) > 2:
        gaps = []
        seconds = 0
        for leg in journey["legs"]:
            if leg["mode"] == "bus":
                gaps.append(seconds)
                seconds = 0
            elif leg["mode"] == "walk":
                seconds += leg["seconds"]
        row["transfer_walks"] = gaps[1:]
        if sum(row["transfer_walks"]) != row["transfer_walk_seconds"]:
            raise ValueError("Inconsistent transfer walks")
    if row["duration_seconds"] != sum(row[k] for k in ("walk_seconds", "wait_seconds", "ride_seconds")):
        raise ValueError("Inconsistent journey duration")
    for branch in journey.get("boarding_options", []):
        final = row["legs"][-1]
        bus = [leg for leg in branch["legs"] if leg["mode"] == "bus"][-1]
        assert bus["from"]["id"] == final["board"]
        exits = final.setdefault("exit_by_route", {})
        for line in bus["boarding_routes"]:
            rid = str(line["route_id"])
            assert rid not in exits and all(str(r["route_id"]) != rid for r in final["boarding_routes"])
            exits[rid] = dict(alight=bus["to"]["id"], name=bus["to"]["name"],
                              walk=branch["egress_walk_seconds"], route=line["route"])
    return row


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas-root", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, help="Use these prepared assets with a frozen source snapshot")
    parser.add_argument("--fit", type=Path, default=ROOT / "data/eta-candidates/october-2026/fit-01-24")
    parser.add_argument("--gtfs", type=Path, default=ROOT / "delhi_buses_static_gtfs_v1.zip")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest-only", action="store_true")
    parser.add_argument("--timetable-only", action="store_true", help="Same route search without historical ETA")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = args.data_root or args.atlas_root / "data"
    manifest = args.output / "cases.json"
    if not manifest.exists():
        manifest.write_text(json.dumps(cohort(data), indent=2) + "\n", encoding="utf-8")
    cases = json.loads(manifest.read_bytes())
    if args.manifest_only:
        return
    sys.path.insert(0, str(args.atlas_root.resolve()))
    from transit.eta import EtaModel
    from transit.endpoints import plan_with_stop_names
    from transit.router import Router
    from transit.walking import Walking

    def fit(path):
        with gzip.open(path, "rt", encoding="utf-8") as src:
            m = EtaModel(json.load(src))
        assert m.available_from.isoformat() == "2026-10-25" and max(m.metadata["train"]) <= "2026-10-24"
        return m

    week = args.fit / "eta_model.json.gz"
    weekend = args.fit / "weekend/eta_model.json.gz"
    model = EtaModel() if args.timetable_only else fit(week)
    if not args.timetable_only:
        model.weekend = fit(weekend)
    suffix = "-timetable" if args.timetable_only else ""
    ledger = args.output / f"forecasts{suffix}.jsonl"
    inputs = {"manifest": digest(manifest), "gtfs": digest(args.gtfs), "weekday_fit": digest(week),
              "weekend_fit": digest(weekend), "source": {p.name: digest(p) for p in
                  sorted((args.atlas_root / "transit").glob("*.py"))},
              "model": "timetable only" if args.timetable_only else "October 1-24 history only",
              "preference": "balanced", "limit": 5,
              "transfer_allowance_seconds": 90, "seed": SEED}
    boarding_asset = data / "boarding-history.npz"
    if boarding_asset.is_file():
        inputs["boarding_history_sha256"] = digest(boarding_asset)
        inputs["sample_seeds"] = sorted({c["seed"] for c in cases if "seed" in c})
    protocol = args.output / f"inputs{suffix}.json"
    if protocol.exists() and json.loads(protocol.read_bytes()) != inputs:
        raise ValueError("Inputs differ from existing forecasts; use a new directory")
    protocol.write_text(json.dumps(inputs, indent=2) + "\n", encoding="utf-8")
    done = {json.loads(line)["id"] for line in ledger.read_bytes().splitlines()} if ledger.exists() else set()
    print(f"Loading public walking map and timetable; {len(cases) - len(done)} forecasts to freeze", flush=True)
    router = Router(args.gtfs, data, Walking(data, use_crossing_access=True), model)
    start = time.monotonic()
    with ledger.open("a", encoding="utf-8") as out:
        for case in cases:
            if case["id"] in done:
                continue
            clock = datetime.fromisoformat(case["depart"])
            result = plan_with_stop_names(router, case["origin"], case["destination"], clock,
                                          asof=clock, eta=model, preference="balanced", limit=5,
                                          max_transfers=1, transfer_buffer_seconds=90,
                                          **({"use_boarding_history": False} if args.timetable_only else {}))
            options = [compact(j) for j in result["journeys"]]
            row = {**case, "journeys": options}
            out.write(json.dumps(row, separators=(",", ":")) + "\n")
            out.flush()
            done.add(case["id"])
            if len(done) % 10 == 0 or len(done) == 1:
                print(f"{len(done)}/{len(cases)} frozen, {time.monotonic()-start:.0f}s elapsed", flush=True)


if __name__ == "__main__":
    main()
