"""Replay published Promon OD requests through the Atlas passenger-map route search."""
import argparse
from contextlib import contextmanager
import csv
from datetime import datetime
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if "ATLAS_SOURCE_ROOT" in os.environ:
    sys.path.insert(0, os.environ["ATLAS_SOURCE_ROOT"])

from transit.endpoints import nearby_alighting_option, plan_with_stop_names
from transit.eta import EtaModel, IST
from transit.router import Router
from transit.walking import Walking


@contextmanager
def result_file(path):
    """A failed rerun preserves the previous completed ledger."""
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", newline="\n", encoding="utf-8",
                                     delete=False) as staged:
        temp = Path(staged.name)
        try:
            yield staged
        except BaseException:
            staged.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def coverage_cases(gtfs):
    with zipfile.ZipFile(gtfs) as archive, archive.open("stops.txt") as raw:
        stops = list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig")))
    rng = np.random.default_rng(7)
    rows = []
    draw = 0
    while len(rows) < 200:
        draw += 1
        a, b = (stops[i] for i in rng.integers(len(stops), size=2))
        dy = (float(b["stop_lat"]) - float(a["stop_lat"])) * 110540
        dx = (float(b["stop_lon"]) - float(a["stop_lon"])) * 111320 * math.cos(math.radians(28.6))
        if 3000 <= math.hypot(dx, dy) <= 15000:
            rows.append(dict(cohort="coverage", pair=len(rows), draw=draw,
                             depart="2026-11-17T09:00:00+05:30",
                             origin=a["stop_name"], destination=b["stop_name"],
                             origin_coord=f'{a["stop_lat"]},{a["stop_lon"]}',
                             destination_coord=f'{b["stop_lat"]},{b["stop_lon"]}'))
    return rows


def forecast(router, model, case, *, diagnose_empty=False):
    moment = datetime.fromisoformat(case["depart"])
    assert moment.tzinfo is not None and moment.utcoffset() == IST.utcoffset(moment)
    settings = dict(asof=moment, eta=model, preference="balanced", limit=5,
                    max_transfers=1, transfer_buffer_seconds=90)
    result = plan_with_stop_names(router, case["origin_coord"], case["destination_coord"], moment, **settings)
    row = dict(case)
    row["options"] = len(result["journeys"])
    if not row["options"]:
        row["warnings"] = result["warnings"]
        if diagnose_empty:
            row["nearby_boarding_platform_advice"] = len(result["direct_from_nearby_platforms"])
            partial = nearby_alighting_option(router, result, moment, **settings)
            if partial:
                row["partial_alighting_stop"] = partial["alighting_stop"]["name"]
    if result["journeys"]:
        first = result["journeys"][0]
        buses = [leg for leg in first["legs"] if leg["mode"] == "bus"]
        for key in ("arrival", "duration_seconds", "walk_seconds", "wait_seconds", "ride_seconds",
                    "access_walk_seconds", "transfer_walk_seconds", "egress_walk_seconds", "transfers"):
            row[key] = first[key]
        assert first["duration_seconds"] == sum(first[key] for key in
                                               ("walk_seconds", "wait_seconds", "ride_seconds"))
        assert int((datetime.fromisoformat(first["arrival"]) - moment).total_seconds()) == first["duration_seconds"]
        row["legs"] = [{"route": bus["route"], "route_id": bus["route_id"],
                        "from": bus["from"]["name"], "from_id": bus["from"]["id"],
                        "to": bus["to"]["name"], "to_id": bus["to"]["id"],
                        "departure": bus["departure"], "arrival": bus["arrival"], "source": bus["source"],
                        "boarding_estimate": (bus.get("boarding_estimate") or {}).get("source"),
                        "boarding_routes": [{"route": r["route"], "route_id": r["route_id"]}
                                            for r in bus.get("boarding_routes", [])]}
                       for bus in buses]
        if first.get("boarding_options"):
            from tools.freeze_journey_holdout import compact
            row["legs"][-1]["exit_by_route"] = compact(first)["legs"][-1]["exit_by_route"]
        row["fastest_returned_seconds"] = min(j["duration_seconds"] for j in result["journeys"])
        if case["cohort"] == "readme":
            row["alternatives"] = [{"duration_seconds": j["duration_seconds"], "arrival": j["arrival"],
                                    "routes": [leg["route"] for leg in j["legs"] if leg["mode"] == "bus"]}
                                   for j in result["journeys"]]
    return row


def score_frozen(ledger, passages, output):
    from tools.score_heldout_journeys import score

    rows = []
    with ledger.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if row["cohort"] != "october":
                continue
            journeys = []
            if row["options"]:
                legs = [{**leg, "board": leg["from_id"], "alight": leg["to_id"]} for leg in row["legs"]]
                journeys.append({**row, "legs": legs})
            rows.append({"id": int(row["pair"]), "depart": row["depart"], "journeys": journeys})
    if {r["id"] for r in rows} != set(range(600)) or len(rows) != 600:
        raise ValueError("Scoring requires the complete frozen October panel")
    router = Router(ROOT / "delhi_buses_static_gtfs_v1.zip", ROOT / "data", None, None)
    with result_file(output) as stream:
        for result in score(rows, passages, router, horizon_hours=4, margin=90):
            stream.write(json.dumps(result, separators=(",", ":")) + "\n")


def checkpoint(cases, args, data, gtfs, router, model):
    """Resume only an identical input panel, with one complete JSON record per request."""
    path = args.output
    pending = path.with_name(path.name + ".partial")
    inputs = path.with_name(path.name + ".inputs.json")
    code = Path(sys.modules[Router.__module__].__file__).resolve().parent
    sources = sorted(code.glob("*.py"))
    assets = [gtfs, data / "boarding-history.npz", data / "metro-entrances.json", *sorted(data.glob("walk*"))]
    assets.extend(sorted(data.rglob("eta_model.json.gz")))

    def digest(file):
        with file.open("rb") as src:
            return hashlib.file_digest(src, "sha256").hexdigest()

    metadata = dict(source={f.name: digest(f) for f in sources}, runner=digest(Path(__file__)),
                    assets={f.relative_to(ROOT).as_posix(): digest(f) for f in assets if f.is_file()},
                    cases=hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest(),
                    count=len(cases), diagnose_empty=args.diagnose_empty)
    if inputs.exists():
        if json.loads(inputs.read_bytes()) != metadata:
            raise ValueError("The saved checkpoint uses different inputs")
    else:
        if path.exists() or pending.exists():
            raise ValueError("Cannot resume a ledger without its input record")
        with result_file(inputs) as src:
            json.dump(metadata, src, indent=1)
    existing = path if path.exists() else pending
    finished = 0
    if existing.exists():
        with existing.open("r+b") as src:
            for case in cases:
                offset = src.tell()
                line = src.readline()
                if not line:
                    break
                if not line.endswith(b"\n") and existing == pending:
                    src.truncate(offset)
                    break
                row = json.loads(line)
                if any(str(row[k]) != str(case[k]) for k in ("cohort", "pair", "depart",
                                                              "origin_coord", "destination_coord")):
                    raise ValueError("Checkpoint requests are out of order")
                finished += 1
            if src.read(1):
                raise ValueError("Checkpoint has extra records")
    if path.exists():
        if finished != len(cases):
            raise ValueError("The completed ledger is incomplete")
        return
    with pending.open("a", encoding="utf-8", newline="\n") as stream:
        for index, case in enumerate(cases[finished:], finished + 1):
            row = forecast(router, model, case, diagnose_empty=args.diagnose_empty)
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            stream.flush()
            if index % 30 == 0:
                print(index, "forecasts", flush=True)
    pending.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--october-manifest", type=Path, help="JSON list of reconstructed requests")
    selection.add_argument("--requests", type=Path, help="The published journey times CSV; repeat all its requests")
    selection.add_argument("--demo-only", action="store_true", help="Return just the README request and its alternatives")
    selection.add_argument("--score-ledger", type=Path, help="Score the frozen complete October forecast JSONL")
    parser.add_argument("--passages", type=Path, help="Directory of dated held-out GPS passage indexes")
    parser.add_argument("--diagnose-empty", action="store_true",
                        help="Also inspect nearby boarding and alighting advice for empty results")
    parser.add_argument("--checkpoint", action="store_true",
                        help="Save and resume each completed request while checking source and asset hashes")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if any(source and source.resolve() == args.output.resolve()
           for source in (args.requests, args.october_manifest, args.score_ledger)):
        parser.error("Choose an output file distinct from the input")
    if args.score_ledger:
        if not args.passages:
            parser.error("--score-ledger requires --passages")
        score_frozen(args.score_ledger, args.passages, args.output)
        return
    gtfs = ROOT / "delhi_buses_static_gtfs_v1.zip"
    if args.requests:
        fields = ("cohort", "pair", "draw", "depart", "origin", "destination",
                  "origin_coord", "destination_coord")
        with args.requests.open(encoding="utf-8-sig", newline="") as source:
            cases = [{key: r[key] for key in fields} for r in csv.DictReader(source)]
    elif args.october_manifest:
        cases = json.loads(args.october_manifest.read_bytes())
    else:
        demo = dict(cohort="readme", pair=0, draw=None, depart="2026-11-17T08:30:00+05:30",
                    origin="ISBT Kashmiri Gate", destination="Nehru Place",
                    origin_coord="28.6676,77.2285", destination_coord="28.5494,77.2510")
        cases = [demo] if args.demo_only else [demo, *coverage_cases(gtfs)]
    data = ROOT / "data"
    # On October issues the deployed model falls back to its smaller, earlier fit.
    # Avoid unpacking the later monthly fits when the whole input predates them.
    monthly_eligible = any(case["depart"][:10] >= "2026-11-01" for case in cases)
    model = EtaModel.load(data, include_forward=monthly_eligible)
    assert not model.recent and not model.weekend.recent
    router = Router(gtfs, data, Walking(data, use_crossing_access=True), model)
    assert router.boarding_history is not None
    assert not model.passages and not model.weekend.passages
    if args.checkpoint:
        checkpoint(cases, args, data, gtfs, router, model)
        return
    with result_file(args.output) as output:
        for index, case in enumerate(cases):
            row = forecast(router, model, case, diagnose_empty=args.diagnose_empty)
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            output.flush()
            if (index + 1) % 30 == 0:
                print(index + 1, "forecasts", flush=True)


if __name__ == "__main__":
    main()
