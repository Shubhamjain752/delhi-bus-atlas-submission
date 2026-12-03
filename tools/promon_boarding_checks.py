"""Check first pickups and connection deadlines separately from the frozen Promon-panel forecasts."""
import argparse
from datetime import datetime
import json
from pathlib import Path

from promon_journey_times import ROOT, EtaModel, Router, Walking, result_file
from transit.endpoints import nearby_alighting_option, plan_with_stop_names


def records(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source]


def epoch(value):
    return datetime.fromisoformat(value).timestamp()


def may_have_deadline(row):
    # A native line deadline is emitted by add_other_lines for a transfer's
    # first leg when its eligible lines have no historical boarding estimate.
    if not row["options"] or not row["transfers"]:
        return False
    leg = row["legs"][0]
    return not leg.get("boarding_estimate") and len(leg.get("boarding_routes", [])) > 1


def native_check(router, model, row, answer, diagnose_empty):
    moment = datetime.fromisoformat(row["depart"])
    settings = dict(eta=model, asof=moment, limit=5, preference="balanced",
                    max_transfers=1, transfer_buffer_seconds=90)
    result = plan_with_stop_names(router, row["origin_coord"], row["destination_coord"], moment, **settings)
    assert row["options"] == len(result["journeys"])
    answer["native_verified"] = True
    if not row["options"]:
        if diagnose_empty:
            answer["warnings"] = result["warnings"]
            answer["nearby_boarding_platform_advice"] = len(result["direct_from_nearby_platforms"])
            partial = nearby_alighting_option(router, result, moment, **settings)
            if partial:
                answer["partial_alighting_stop"] = partial["alighting_stop"]["name"]
        return
    choice = result["journeys"][0]
    for field in ("duration_seconds", "arrival", "walk_seconds", "wait_seconds", "ride_seconds", "transfers"):
        assert choice[field] == row[field], (row["cohort"], row["pair"], field)
    buses = [leg for leg in choice["legs"] if leg["mode"] == "bus"]
    assert len(buses) == len(row["legs"])
    for index, (leg, frozen) in enumerate(zip(buses, row["legs"])):
        assert all(leg[k] == frozen[k] for k in ("route_id", "route", "departure", "arrival"))
        assert (leg["from"]["id"], leg["to"]["id"]) == (frozen["from_id"], frozen["to_id"])
        native = leg.get("boarding_routes", [])
        labels = [l["route"] for l in native]
        saved = [l["route"] if isinstance(l,dict) else l for l in frozen["boarding_routes"]]
        assert labels == saved
        times = {str(l["route_id"]):l["board_by_for_connection"] for l in native if l.get("board_by_for_connection")}
        if times:
            names = {str(l["route_id"]):l["route"] for l in native if str(l["route_id"]) in times}
            answer["issued_deadlines"].append({"leg":index+1, "lines":times,"line_labels":names})
    if may_have_deadline(row):
        assert answer["issued_deadlines"], row["pair"]


def strict_errors(row, observed, answer):
    first = next(iter(observed["results"]), {"status":"no_atlas_itinerary", "legs":[]})
    second = next(iter(observed["trace_resolved_results"]), first)
    answer.update(status=first["status"], trace_resolved_status=second["status"])
    for index,leg in enumerate(first["legs"]):
        # Same first-bus acceptance rule as the primary physical pickup replay.
        accepted = index < len(first["legs"]) - 1 or first["status"] in (
            "complete", "same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit")
        route = str(leg["route_id"])
        if accepted and index == 0:
            lo,hi = leg["board_lower"],leg["board_upper"]
            assert leg["ready_upper"] <= lo <= hi
            answer.update(pickup_route_id=route, pickup_lower=lo, pickup_upper=hi,
                          pickup_error_min=(epoch(row["legs"][0]["departure"]) - (lo+hi)/2) / 60)
        for check in answer["issued_deadlines"]:
            if check["leg"] != index+1 or not accepted:
                continue
            if route not in check["lines"]:
                check["status"] = "observed_line_has_no_deadline"
                continue
            lo,hi = leg["board_lower"],leg["board_upper"]
            deadline = epoch(check["lines"][route])
            check["status"] = ("by_deadline" if hi <= deadline else "after_deadline"
                               if lo > deadline else "pickup_overlaps_deadline")
            check.update(observed_route_id=route, pickup_lower=lo, pickup_upper=hi)
    for check in answer["issued_deadlines"]:
        check.setdefault("status", "eligible_pickup_unresolved")
    unsafe = [c["leg"] for c in answer["issued_deadlines"] if c["status"] in ("after_deadline", "pickup_overlaps_deadline")]
    if "pickup_error_min" in answer and 1 not in unsafe:
        answer["deadline_safe_pickup_error_min"] = answer["pickup_error_min"]
    if first["status"] == "complete" and not unsafe:
        answer["deadline_safe_arrival_error_min"] = first["forecast_error_seconds"]/60


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledgers", nargs="+", type=Path, required=True)
    p.add_argument("--outcomes", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--diagnose-november", action="store_true",
                   help="Also examine ordinary-search failures and check two October queries under the mixed-date loader")
    args = p.parse_args()
    rows = [r for file in args.ledgers for r in records(file)]
    observations = {r["id"]:r for r in records(args.outcomes)}
    assert len(observations) == 600
    data = ROOT / "data"
    router = model = None
    with result_file(args.output) as out:
        for row in rows:
            answer = {k:row[k] for k in ("cohort","pair")}
            answer.update(native_verified=False, issued_deadlines=[])
            extra = args.diagnose_november and (row["cohort"]=="coverage" and not row["options"]
                                               or row["cohort"]=="october" and int(row["pair"])<2)
            if may_have_deadline(row) or extra:
                if router is None:
                    model = EtaModel.load(data, include_forward=True)
                    assert not model.recent and not model.weekend.recent
                    router = Router(ROOT/"delhi_buses_static_gtfs_v1.zip", data, Walking(data,use_crossing_access=True), model)
                native_check(router, model, row, answer, extra)
            if row["cohort"]=="october":
                strict_errors(row, observations[int(row["pair"])], answer)
            out.write(json.dumps(answer, separators=(",", ":"))+"\n")


if __name__=="__main__":
    main()
