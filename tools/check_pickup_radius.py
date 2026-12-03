"""Replay published first-pickup instructions with a different GPS stop radius."""
import argparse
from collections import ChainMap, defaultdict
import csv
from datetime import date, datetime
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
from google.transit import gtfs_realtime_pb2
from numba import types
from numba.typed import Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.fleet_gps import FIX
from tools.index_journey_gps import identify, platform_grid
from tools.score_heldout_journeys import Visit, branch_checker, follow
from transit.eta import IST
from transit.router import Router


def read_positions(paths):
    buses, trips, fixes = {}, {}, []
    digest = hashlib.sha256()
    for path in paths:
        received = int(path.name.split("-")[1])
        payload = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + hashlib.sha256(payload).digest())
        packet = gtfs_realtime_pb2.FeedMessage.FromString(gzip.decompress(payload))
        for entity in packet.entity:
            if not entity.HasField("vehicle"):
                continue
            vehicle = entity.vehicle
            bus, trip = vehicle.vehicle.id, vehicle.trip.trip_id
            route, stamp = vehicle.trip.route_id, vehicle.timestamp
            if not (bus and trip and route.isdecimal() and stamp and 0 <= received - stamp <= 90
                    and vehicle.HasField("position")):
                continue
            point = vehicle.position
            if not (27.5 <= point.latitude <= 29.8 and 76.5 <= point.longitude <= 78):
                continue
            if trip not in trips:
                match = re.fullmatch(r"\d+_(\d{2})_(\d{2})", trip)
                minute = int(match[1]) * 60 + int(match[2]) if match else -1
                trips[trip] = len(trips) + 1, minute
            trip_id, minute = trips[trip]
            fixes.append((buses.setdefault(bus, len(buses) + 1), trip_id, int(route), minute,
                          stamp, received, point.latitude, point.longitude))
    data = np.array(fixes, dtype=FIX)
    data = data[np.lexsort((data["bus"], data["obs"]))]
    return data, digest.hexdigest()


def score_first(row, visits, route_ids, check, horizon):
    if not row["board_id"]:
        return "no_bus", {}, None
    board, alight = int(row["board_id"]), int(row["first_exit_id"])
    eligible = [route_ids[name] for name in row["eligible_first_lines"].split(" / ")]
    leg = {"route_id": route_ids[row["reference_line"]], "board": board, "alight": alight,
           "boarding_routes": [{"route_id": route} for route in eligible]}
    limits = json.loads(row["advertised_board_by_IST_by_leg_and_line"] or "{}").get("1", {})
    deadlines = {route_ids[key]: datetime.fromisoformat(value).timestamp() for key, value in limits.items()}
    filtered = {(route, board): [hit for hit in visits.get((route, board), ())
                                 if hit.upper <= cutoff or (hit.lower and hit.lower <= cutoff)]
                for route, cutoff in deadlines.items()}
    start = int(datetime.fromisoformat(row["access_ready_IST"]).timestamp())
    journey = {"legs": [leg], "arrival": row["forecast_destination_IST"], "access_walk_seconds": 0,
               "egress_walk_seconds": 0}
    result = follow(journey, ChainMap(filtered, visits), start, horizon, check, 0)
    hit = result["legs"][0]
    actual = int(hit["route_id"])
    if hit.get("board_upper") and actual in deadlines and hit["board_upper"] > deadlines[actual]:
        return "pickup_overlaps_connection_deadline", hit, None
    status = result["status"]
    if status in {"complete", "same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit"}:
        forecast = datetime.fromisoformat(row["forecast_first_pickup_IST"]).timestamp()
        return status, hit, (forecast - (hit["board_lower"] + hit["board_upper"]) / 2) / 60
    return status, hit, None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--recordings", type=Path, required=True, help="Folder containing dated positions-*.pb.gz snapshots")
    p.add_argument("--cases", type=Path, default=ROOT / "docs/november-pickup-revision-cases.csv")
    p.add_argument("--radius", type=int, required=True, help="Distance in metres from a platform")
    p.add_argument("--output", type=Path, required=True, help="New CSV for this replay")
    args = p.parse_args()
    if args.radius <= 0 or args.output.resolve() == args.cases.resolve():
        p.error("Choose a positive radius and an output distinct from the original case ledger")
    with args.cases.open(encoding="utf-8-sig", newline="") as s:
        cases = list(csv.DictReader(s))
    router = Router(ROOT / "delhi_buses_static_gtfs_v1.zip", ROOT / "data", None, None)
    grid = platform_grid(router.cache_path)
    route_ids = {name: int(key) for key, (name, _) in router.routes.items()}
    if len(route_ids) != len(router.routes):
        raise ValueError("Matching published line names requires a unique name for each directed line")
    audit, rows = {}, []
    for day in sorted({r["departure_IST"][:10] for r in cases}):
        paths = sorted((args.recordings / day).glob("positions-*.pb.gz"))
        if not paths:
            raise FileNotFoundError(f"No recorded positions for {day}")
        data, fingerprint = read_positions(paths)
        states = Dict.empty(types.uint64, types.UniTuple(types.int64, 7))
        events = identify(data, grid, states, np.zeros(1, dtype="i8"), args.radius)
        visits = defaultdict(list)
        for route, stop, track, lower, upper, minute in events.tolist():
            visits[route, stop].append(Visit(track, lower, upper, minute))
        horizon = int(paths[-1].name.split("-")[1])
        audit[day] = dict(packets=len(paths), input_sha256=fingerprint, fresh_positions=len(data),
                          passages=len(events), last_receipt_epoch=horizon)
        check = branch_checker(router, date.fromisoformat(day))
        for row in (r for r in cases if r["departure_IST"].startswith(day)):
            status, hit, error = score_first(row, visits, route_ids, check, horizon)
            original = row["pickup_signed_error_min"]
            if args.radius == 45 and (bool(original) != (error is not None)
                    or (original and abs(float(original) - error) > 1.e-6)):
                raise ValueError(f"Registered score disagrees for {row['case']}, {row['planner']}")
            result = {k: row[k] for k in ("case", "sample", "planner", "information")}
            result.update(registered_error_min=original, radius_m=args.radius, signed_error_min=error,
                          outcome=status, observed_line=(router.routes[hit["route_id"]][0] if error is not None else ""))
            for key in ("board_lower", "board_upper"):
                result[key + "_IST"] = datetime.fromtimestamp(hit[key], IST).isoformat() if hit.get(key) else ""
            rows.append(result)
    with args.output.open("w", newline="", encoding="utf-8") as s:
        out = csv.DictWriter(s, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    info = dict(radius_m=args.radius, registered_ledger_sha256=hashlib.sha256(args.cases.read_bytes()).hexdigest(),
                recordings=audit)
    args.output.with_suffix(".inputs.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
