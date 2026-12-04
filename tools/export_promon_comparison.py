"""Export the December Atlas comparison without raw observations or vehicle identifiers."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import mean, median

IST = timezone(timedelta(hours=5, minutes=30))


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, IST).isoformat() if timestamp is not None else ""


def read(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def export(ledger, outcomes, checked):
    observations = {int(r["id"]): r for r in read(outcomes)}
    checks = {(r["cohort"], int(r["pair"])): r for r in read(checked)}
    rows = []
    for r in read(ledger):
        key = r["cohort"], int(r["pair"])
        check = checks.pop(key)
        observed = observations.pop(key[1])["results"] if key[0] == "october" else []
        hit = observed[0] if observed else {}
        item = {k: r.get(k, "") for k in (
            "cohort", "pair", "draw", "depart", "origin", "destination", "origin_coord", "destination_coord",
            "options", "arrival", "duration_seconds", "walk_seconds", "wait_seconds", "ride_seconds", "transfers",
        )}
        legs = r.get("legs", [])
        item["exit_by_route"] = json.dumps(legs[-1].get("exit_by_route", {}), sort_keys=True) if legs else "{}"
        item["platforms"] = " | ".join(f"{leg['from_id']} to {leg['to_id']}" for leg in legs)
        item["lines"] = " | ".join("/".join(a["route"] for a in leg.get("boarding_routes", []))
                                   or leg["route"] for leg in legs)
        item["predicted_pickup"] = legs[0]["departure"] if legs else ""
        item["gps_status"] = hit.get("status", "no_plan" if not r["options"] else "no_observation_window")
        item["pickup_from"] = iso(check.get("pickup_lower"))
        item["pickup_until"] = iso(check.get("pickup_upper"))
        item["simulated_finish_from"] = iso(hit.get("arrival_lower"))
        item["simulated_finish_until"] = iso(hit.get("arrival_upper"))
        item["deadline_check"] = " | ".join(x.get("status", "") for x in check["issued_deadlines"])
        item["strict_error_seconds"] = hit.get("forecast_error_seconds", "") if hit.get("status") == "complete" else ""
        for column, metric in (("pickup_error_s", "deadline_safe_pickup_error_min"),
                               ("deadline_checked_error_seconds", "deadline_safe_arrival_error_min")):
            item[column] = round(check[metric] * 60, 2) if metric in check else ""
        rows.append(item)
    if checks or observations or len(rows) != 801:
        raise ValueError("Expected 600 October searches, 200 November searches and the published example")
    return rows


def summarize(rows):
    for cohort in ("october", "coverage", "readme"):
        group = [r for r in rows if r["cohort"] == cohort]
        found = [r for r in group if int(r["options"])]
        typical = median(int(r["duration_seconds"]) for r in found) / 60
        direct = sum(int(r["transfers"]) == 0 for r in found)
        print(f"{cohort}: {len(found)}/{len(group)} found, {direct} direct, median {typical:.2f} min")
    for field in ("pickup_error_s", "strict_error_seconds", "deadline_checked_error_seconds"):
        errors = [abs(float(r[field])) / 60 for r in rows if r[field] != ""]
        print(f"{field}: {len(errors)}, mean {mean(errors):.2f}, median {median(errors):.2f} min,"
              f" {sum(e <= 10 for e in errors)} within ten minutes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs=3, type=Path, metavar=("FORECASTS", "OUTCOMES", "CHECKS"))
    parser.add_argument("--csv", type=Path, default=Path(__file__).resolve().parents[1] / "docs/promon-december.csv")
    args = parser.parse_args()
    if args.inputs:
        rows = export(*args.inputs)
        with args.csv.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    else:
        with args.csv.open(encoding="utf8", newline="") as f:
            rows = list(csv.DictReader(f))
    summarize(rows)


if __name__ == "__main__":
    main()
