"""Recreate one planner's first choices on the public panel, without reading GPS outcomes."""
import argparse
import csv
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from compare_joint import DAYS, ROOT

FEED = ROOT / "delhi_buses_static_gtfs_v1.zip"


def requests(path):
    # Only read the registered inputs. All arms repeat the same coordinates.
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            if r["arm"] == "joint_base":
                yield {k: r[k] for k in ("id", "kind", "origin", "destination", "depart", "band")}


def atlas(checkout):
    sys.path.insert(0, str(checkout))
    from transit.endpoints import plan_with_stop_names
    from transit.eta import EtaModel
    from transit.router import Router
    from transit.walking import Walking
    from freeze_journey_holdout import compact

    data = ROOT / "data"
    model = EtaModel.load(data, include_forward=True)
    router = Router(FEED, data, Walking(data, use_crossing_access=True), model)
    if router.boarding_history is None:
        raise ValueError("Missing boarding history")

    def predict(case, when):
        result = plan_with_stop_names(router, case["origin"], case["destination"], when,
                                      asof=when, eta=model, limit=5, preference="balanced",
                                      max_transfers=1, transfer_buffer_seconds=90)
        return dict(journeys=[compact(j) for j in result["journeys"][:1]])
    return predict


def raftaar(checkout):
    sys.path.insert(0, str(checkout))
    from raftaar.planner.journeys import Planner
    from raftaar.planner.build import TRANSFER_PENALTY_S

    planner = Planner()
    with ZipFile(FEED) as z:
        with io.TextIOWrapper(z.open("routes.txt"), encoding="utf-8-sig") as f:
            ids = {r["route_short_name"]: r["route_id"] for r in csv.DictReader(f)}

    def predict(case, when):
        points = [tuple(map(float, case[k].split(","))) for k in ("origin", "destination")]
        raw = planner.plan(*points, when.timestamp())
        journeys = []
        for option in raw["options"][:1]:
            legs, walks = [], []
            steps = option["legs"]
            if not any(s["mode"] == "bus" for s in steps):
                continue
            for step in steps[1:-1]:
                if step["mode"] == "walk":
                    walks[-1] += max(0, round(60*step["minutes"]) - TRANSFER_PENALTY_S)
                    continue
                routes = [dict(route_id=ids[r["route"]]) for r in step["lines"]]
                board, exit_stop = step["board"], step["alight"]
                legs.append(dict(route_id=routes[0]["route_id"], route=step["lines"][0]["route"],
                                 boarding_routes=routes, board=str(board["id"]), alight=str(exit_stop["id"]),
                                 board_name=board["name"], alight_name=exit_stop["name"]))
                walks.append(0)
            arrival = when + timedelta(seconds=round(60*option["duration_min"]))
            journeys.append(dict(arrival=arrival.isoformat(), legs=legs, transfer_walks=walks[:-1],
                                 access_walk_seconds=round(60*steps[0]["minutes"]),
                                 egress_walk_seconds=round(60*steps[-1]["minutes"]),
                                 walk_seconds=round(60*option["walk_min"])))
        return dict(native=raw, journeys=journeys)
    return predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("joint_base", "joint_final", "raftaar"))
    parser.add_argument("checkout", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--csv", type=Path, default=ROOT/"docs/joint-comparison.csv")
    args = parser.parse_args()
    predict = (raftaar if args.arm == "raftaar" else atlas)(args.checkout.resolve())
    args.output.mkdir(parents=True, exist_ok=True)
    cases = list(requests(args.csv))
    for day in DAYS:
        batch = [c for c in cases if c["depart"].startswith(day)]
        if len(batch) != 54:
            raise ValueError("Unexpected request count")
        manifest = args.output / (day+"-joint-cases.json")
        if manifest.exists() and json.loads(manifest.read_bytes()) != batch:
            raise ValueError("Conflicting requests")
        manifest.write_text(json.dumps(batch, indent=2)+"\n", encoding="utf8")
        with (args.output/(day+"-joint-"+args.arm+"-forecasts.jsonl")).open("x", encoding="utf8") as f:
            for case in batch:
                forecast = predict(case, datetime.fromisoformat(case["depart"]))
                f.write(json.dumps({**case, **forecast})+"\n")


if __name__ == "__main__":
    main()
