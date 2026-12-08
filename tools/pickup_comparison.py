"""Repeat the first-bus experiment. Forecasts never read the outcome directory.

Use separate Python processes for each checkout. See docs/first-bus-comparison.md.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

from tools.freeze_december_panel import FEED, atlas_plan, build

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "docs" / "first-bus-requests.csv"
PANEL_HASH = "53b60a7cd9303439d322aa9f3090e666d8e392fc9beb9ee374d45735ec498c0e"
FOLLOW_UP_HASH = "ab6694bc4ba9e570e3e0f54d02eacb193996142a75e831a52366742876c392b6"


def requests(follow_up=False):
    path = ROOT / "docs" / "first-bus-follow-up.csv" if follow_up else PANEL
    expected, size = (FOLLOW_UP_HASH, 108) if follow_up else (PANEL_HASH, 228)
    if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
        raise ValueError("Requests differ from the fixed test panel")
    with path.open(encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp))
    if len(rows) != size or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"Expected all {size} distinct requests")
    return rows


def atlas(checkout):
    sys.path.insert(0, str(checkout))
    from transit.endpoints import plan_with_stop_names
    from transit.eta import EtaModel
    from transit.router import Router
    from transit.walking import Walking
    import transit.router

    if checkout not in Path(transit.router.__file__).resolve().parents:
        raise RuntimeError("Use a fresh interpreter for each planner")
    data = checkout / "data"
    model = EtaModel.load(data, include_forward=True)
    router = Router(checkout / FEED, data, Walking(data, use_crossing_access=True), model)
    if router.boarding_history is None or not router.transfer_index:
        raise RuntimeError("Missing boarding history or walking index")

    def predict(case, when):
        response = plan_with_stop_names(
            router, case["origin"], case["destination"], when, asof=when, eta=model,
            max_transfers=3, limit=5, preference="balanced", transfer_buffer_seconds=90,
            transfer_walk_m=400)
        first = next(iter(response["journeys"]), None)
        changes = [dict(rank=i, plan=j) for i,j in enumerate(response["journeys"],1)
                   if j.get("connection_update")]
        return dict(plan=atlas_plan(first, when), details=dict(first=first, changes=changes))
    return predict


def forecast(args):
    checkout = args.checkout.resolve()
    if args.planner == "raftaar":
        _, predict = build("raftaar", checkout, ROOT / FEED, {})
    else:
        predict = atlas(checkout)
    with args.output.open("x", encoding="utf8") as fp:
        for case in requests(args.follow_up):
            result = predict(case, datetime.fromisoformat(case["depart"]))
            print(json.dumps(dict(case=case, **result), default=float, allow_nan=False), file=fp, flush=True)


def evidence_file(folder, day, cases):
    index = folder / (day + ".npz")
    end = datetime.fromisoformat(day + "T23:59:59+05:30").timestamp()
    if not day.startswith("2026-10-"):
        meta = json.loads(index.with_suffix(".json").read_bytes())
        if meta["day"] != day or hashlib.sha256(index.read_bytes()).hexdigest() != meta["index_sha256"]:
            raise ValueError("Wrong recording or checksum")
        end = meta["to_receipt"]
        if not all(meta["from_receipt"] <= datetime.fromisoformat(r["depart"]).timestamp() <= end for r in cases):
            raise ValueError("Request outside recorded period")
    return index, end


def checked_rows(path, follow_up=False):
    rows = [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]
    if [x["case"] for x in rows] != requests(follow_up):
        raise ValueError("Need the registered requests in order, including empty results")
    return rows


def fixed_wait(args):
    """Keep each planner's walk, lines and itinerary. Estimate just the first pickup."""
    import numpy as np
    from transit.boarding_history import BoardingHistory
    from transit.common_lines import first_bus_forecast, pickup_outlook

    with np.load(ROOT / "data" / "boarding-history.npz") as archive:
        history = BoardingHistory(archive)
    rows = checked_rows(args.forecasts, args.follow_up)
    with args.output.open("x", encoding="utf8") as fp:
        for row in rows:
            plan, case = row["plan"], row["case"]
            forecast = extended = None
            if plan:
                when = datetime.fromisoformat(case["depart"])
                days, cut = history.dates(when.date(), when.date())
                leg = plan["legs"][0]
                ids = {leg["route_id"], *(x["route_id"] for x in leg.get("boarding_routes", []))}
                ids.update(leg.get("exit_by_route", {}))
                walk = plan["access_walk_seconds"]
                ready = when.hour * 3600 + when.minute * 60 + when.second + walk
                outlook = pickup_outlook(history, days, cut, leg["board"], sorted(ids), ready)
                if outlook and outlook["median_wait_s"] is not None:
                    forecast = walk + outlook["median_wait_s"]
                full = first_bus_forecast(history, days, cut, leg["board"], sorted(ids), ready)
                if full:
                    extended = walk + full["wait_seconds"]
            print(json.dumps(dict(id=case["id"], fixed_pickup_s=forecast,
                                  extended_pickup_s=extended)), file=fp)


def score(args):
    from tools.december_panel import score_one
    from tools.score_heldout_journeys import Router, branch_checker, observation_keys, read_visits
    rows = checked_rows(args.forecasts, args.follow_up)
    router = Router(ROOT / FEED, ROOT / "data", None, None)
    with args.output.open("x", encoding="utf8") as fp:
        for day in sorted({x["case"]["depart"][:10] for x in rows}):
            batch = [x for x in rows if x["case"]["depart"].startswith(day)]
            folder = args.october if day.startswith("2026-10-") else (
                args.november if day.startswith("2026-11-") else args.december)
            index, end = evidence_file(folder, day, [x["case"] for x in batch])
            keys = {k for x in batch if x["plan"] for leg in x["plan"]["legs"] for k in observation_keys(leg)}
            visits = read_visits(index, keys)
            check = branch_checker(router, datetime.fromisoformat(day).date())
            for x in batch:
                case, plan = x["case"], x["plan"]
                observed = score_one(case, "first", plan, visits, end, check)
                first = x.get("details", {}).get("first") or {}
                bus = next((l for l in first.get("legs", []) if l["mode"] == "bus"), {})
                median = ((bus.get("first_bus_forecast") or {}).get("at") if args.follow_up
                          else (bus.get("pickup_outlook") or {}).get("median_at"))
                error = None
                if median and observed["pickup_lo"] != "":
                    interval = (observed["pickup_lo"] + observed["pickup_hi"]) / 2
                    elapsed = datetime.fromisoformat(median) - datetime.fromisoformat(case["depart"])
                    error = elapsed.total_seconds() - interval
                result = {k: observed[k] for k in ("id", "status", "pickup_error_s", "finish_error_s")}
                result.update(planned=bool(plan), median_error_s=error,
                              prediction_s=observed["pickup_prediction_s"])
                print(json.dumps(result), file=fp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True)
    make = actions.add_parser("forecast")
    make.add_argument("output", type=Path)
    make.add_argument("--checkout", type=Path, default=ROOT)
    make.add_argument("--planner", choices=["atlas", "raftaar"], default="atlas")
    make.set_defaults(run=forecast)
    fixed = actions.add_parser("fixed-wait")
    fixed.add_argument("forecasts", type=Path)
    fixed.add_argument("output", type=Path)
    fixed.set_defaults(run=fixed_wait)
    measure = actions.add_parser("score")
    measure.add_argument("forecasts", type=Path)
    measure.add_argument("output", type=Path)
    for month in ("october", "november", "december"):
        measure.add_argument("--" + month, type=Path, required=True)
    measure.set_defaults(run=score)
    for action in (make, fixed, measure):
        action.add_argument("--follow-up", action="store_true",
                            help="Use the 108 new trips and the eight-hour pickup estimate")
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
