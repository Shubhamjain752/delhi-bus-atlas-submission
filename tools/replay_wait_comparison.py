"""Recreate Atlas first choices for the December comparison using only earlier GPS history."""
import argparse
import csv
from datetime import date, datetime
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from transit.endpoints import plan_with_stop_names
from transit.eta import EtaModel
from transit.router import Router
from transit.walking import Walking


def planner(day, gtfs):
    data = ROOT / "data"
    october = day == "2026-10-21"
    fit = data if october else data / "from-2026-11"
    def read_model(path):
        with gzip.open(path, "rt", encoding="utf-8") as source:
            model = EtaModel(json.load(source))
        if max(model.metadata["train"]) >= day:
            raise ValueError("Ride history reaches the test date")
        return model

    model = read_model(fit / "eta_model.json.gz")
    model.weekend = read_model(fit / "weekend/eta_model.json.gz")
    router = Router(gtfs, data, Walking(data, use_crossing_access=True), model)
    history = router.boarding_history
    if history is None or history.start != date(2026, 10, 1) or history.end != date(2026, 11, 1):
        raise ValueError("Use the repository's October boarding history and DTC v32 timetable")
    if october:
        # Reproduce the study's 1–18 October archive in memory. passages()
        # enforces the exclusive minute cutoff, including after midnight.
        history.split = date(2026, 10, 14)
        history.end = date(2026, 10, 19)
    return router, model


def prediction(router, model, row, output=None):
    moment = datetime.fromisoformat(row["depart"])
    result = plan_with_stop_names(
        router, row["origin"], row["destination"], moment, asof=moment, eta=model,
        preference="balanced", max_transfers=1, limit=5, transfer_buffer_seconds=90,
    )
    if output is not None:
        from freeze_journey_holdout import compact
        alternatives = []
        for option in result.get("other_exits", []):
            journey = compact(option["journey"])
            leg = journey["legs"][0]
            ids = option["additional_route_ids"]
            leg["boarding_routes"] = [line for line in leg["boarding_routes"] if line["route_id"] in ids]
            leg["route_id"] = ids[0]
            alternatives.append(journey)
        direct = bool(result["journeys"]) and sum(
            leg["mode"] == "bus" for leg in result["journeys"][0]["legs"]
        ) == 1
        print(json.dumps(dict(id=row["case"], direct=direct, alternatives=alternatives)), file=output, flush=True)
    if not result["journeys"]:
        return "", "", "", ""
    first = result["journeys"][0]
    buses = [leg for leg in first["legs"] if leg["mode"] == "bus"]
    platforms = " | ".join(f"{leg['from']['id']} to {leg['to']['id']}" for leg in buses)
    lines = " | ".join("/".join(line["route"] for line in leg.get("boarding_routes", []))
                       or leg["route"] for leg in buses)
    return platforms, lines, buses[0]["departure"], first["arrival"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gtfs", type=Path, default=ROOT / "delhi_buses_static_gtfs_v1.zip")
    parser.add_argument("--case", help="Run just this case ID from the comparison CSV")
    parser.add_argument("--exits", type=argparse.FileType("x", encoding="utf8"),
                        help="Also save the extra lines and exits offered for each request as JSON lines")
    args = parser.parse_args()
    with (ROOT / "docs/wait-comparison.csv").open(encoding="utf-8", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["planner"] == "Atlas"
                and (args.case is None or row["case"] == args.case)]
    if not rows:
        parser.error("No matching cases")
    differences = 0
    for day in sorted({row["depart"][:10] for row in rows}):
        router, model = planner(day, args.gtfs)
        for row in rows:
            if not row["depart"].startswith(day):
                continue
            actual = prediction(router, model, row, args.exits)
            expected = tuple(row[field] for field in ("platforms", "lines", "predicted_pickup", "predicted_arrival"))
            if actual != expected:
                differences += 1
                print(row["case"], "recorded", expected, "current", actual)
        del router, model
    print(f"{len(rows)} requests checked, {differences} changed")
    return int(differences > 0)


if __name__ == "__main__":
    raise SystemExit(main())
