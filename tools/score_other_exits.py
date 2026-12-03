"""Check the additional direct lines on their own, using the dated GPS passage indexes."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path

from score_heldout_journeys import ROOT, IST, Router, branch_checker, eligible_lines, epoch, follow, read_visits


def iso(t):
    return datetime.fromtimestamp(t, IST).isoformat() if t is not None else ""


def order(a, b):
    if not all((*a, *b)):
        return ""
    if a[1] < b[0]:
        return "extra earlier"
    return "original earlier" if b[1] < a[0] else "overlap"


def score(row, journey, visits, end, check):
    leg, = journey["legs"]
    assert row["platforms"].split(" to ")[0] == str(leg["board"])
    assert int(row["first_walk_s"]) == journey["access_walk_seconds"]
    result = follow(journey, visits, epoch(row["depart"]), end, check)
    obs = result["legs"][0]
    status = result["status"]
    if obs.get("board_lower") and obs["board_lower"] < epoch(row["depart"]) + journey["access_walk_seconds"]:
        status = "readiness_overlaps_pickup_interval"
    timed = status in {"complete", "same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit"}
    lines = leg["boarding_routes"]
    walk = journey["egress_walk_seconds"]
    target = epoch(row["predicted_arrival"])
    cutoffs = {str(line["route_id"]): target - line["ride_seconds"] - walk for line in lines}
    timing = ""
    if timed:
        cutoff = cutoffs[str(obs["route_id"])]
        timing = ("in time" if obs["board_upper"] <= cutoff else
                  "too late" if obs["board_lower"] > cutoff else "overlap")
    pickup = (iso(obs["board_lower"]), iso(obs["board_upper"])) if timed else ("", "")
    finish = (iso(result["arrival_lower"]), iso(result["arrival_upper"])) if status == "complete" else ("", "")
    original_pickup = row["pickup_from"], row["pickup_until"]
    original_finish = row["simulated_finish_from"], row["simulated_finish_until"]
    return dict(case=row["case"], original_forecast=row["predicted_arrival"],
                board_by=" | ".join(line["route"] + " " + iso(cutoffs[str(line["route_id"])]) for line in lines),
                observed_vs_target=timing, board=leg["board_name"], original_exit=row["exit"],
                other_exit=leg["alight_name"], extra_lines="/".join(line["route"] for line in lines),
                original_walk_s=row["last_walk_s"], other_walk_s=walk,
                original_status=row["gps_status"], other_status=status,
                original_pickup_from=original_pickup[0], original_pickup_to=original_pickup[1],
                other_pickup_from=pickup[0], other_pickup_to=pickup[1], pickup_order=order(pickup, original_pickup),
                original_finish_from=original_finish[0], original_finish_to=original_finish[1],
                other_finish_from=finish[0], other_finish_to=finish[1], finish_order=order(finish, original_finish))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exits", type=Path, help="JSON lines from replay_wait_comparison.py --exits")
    parser.add_argument("indexes", type=Path, help="Dated .npz GPS indexes and .json files giving to_receipt")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (ROOT / "docs/wait-comparison.csv").open(encoding="utf8", newline="") as source:
        baseline = {r["case"]: r for r in csv.DictReader(source) if r["planner"] == "Atlas"}
    requests = [json.loads(line) for line in args.exits.read_bytes().splitlines()]
    if len(requests) != len(baseline) or {r["id"] for r in requests} != set(baseline):
        raise ValueError("Expected one replay per published Atlas request")
    print("Direct first choices", sum(r["direct"] for r in requests),
          "with alternatives", sum(bool(r["alternatives"]) for r in requests))
    router = Router(ROOT / "delhi_buses_static_gtfs_v1.zip", ROOT / "data", None, None)
    rows = []
    for day in sorted({r["depart"][:10] for r in baseline.values()}):
        items = [(baseline[r["id"]], j) for r in requests if baseline[r["id"]]["depart"].startswith(day)
                 for j in r["alternatives"]]
        wanted = {(line, int(leg[k])) for _, j in items for leg in j["legs"]
                  for line in eligible_lines(leg) for k in ("board", "alight")}
        visits = read_visits(args.indexes / (day + ".npz"), wanted)
        end = json.loads((args.indexes / (day + ".json")).read_bytes())["to_receipt"]
        check = branch_checker(router, datetime.fromisoformat(day).date())
        rows.extend(score(row, journey, visits, end, check) for row, journey in items)
    with args.output.open("x", encoding="utf8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
