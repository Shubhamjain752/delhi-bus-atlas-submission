"""Compare the first recommendation on identical, frozen passenger searches."""
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import random
from statistics import mean

from summarize_journey_holdout import journey_result, quantile, read_rows, summarize


def load_arm(folder, manifest, field):
    forecasts = read_rows(folder / "forecasts.jsonl")
    scores = read_rows(folder / "scores.jsonl")
    if manifest.keys() != forecasts.keys() or manifest.keys() != scores.keys():
        raise ValueError(f"Incomplete ledgers in {folder}")
    rows = {}
    for key, case in manifest.items():
        forecast = forecasts[key]
        if any(forecast.get(k) != case[k] for k in ("origin", "destination", "depart")):
            raise ValueError(f"Search mismatch: {key}")
        row = journey_result(forecast, scores[key][field])
        first = next(iter(forecast["journeys"]), {})
        row["group_offered"] = any(len(leg.get("boarding_routes", [])) > 1 for leg in first.get("legs", []))
        row["historical_wait_offered"] = any(leg.get("boarding_estimate") for leg in first.get("legs", []))
        rows[key] = row
    return rows


def paired(a, b):
    keys = [k for k in a if a[k]["status"] == b[k]["status"] == "complete"]
    out = {"paired": len(keys), "first_only_complete": sum(r["status"] == "complete" for r in a.values()) - len(keys),
           "second_only_complete": sum(r["status"] == "complete" for r in b.values()) - len(keys)}
    if not keys:
        return out
    delta = {k: (abs(b[k]["error_seconds"]) - abs(a[k]["error_seconds"])) / 60 for k in keys}
    actual = [b[k]["sim_arrival_epoch"] - a[k]["sim_arrival_epoch"] for k in keys]
    out.update(first_mae_min=round(mean(abs(a[k]["error_seconds"]) / 60 for k in keys), 2),
               second_mae_min=round(mean(abs(b[k]["error_seconds"]) / 60 for k in keys), 2),
               difference_min=round(mean(delta.values()), 2),
               second_closer=sum(v < 0 for v in delta.values()), tied=sum(v == 0 for v in delta.values()),
               first_closer=sum(v > 0 for v in delta.values()),
               second_route_arrived_earlier=sum(v < 0 for v in actual),
               first_route_arrived_earlier=sum(v > 0 for v in actual), same_arrival=actual.count(0),
               first_within_ten=sum(abs(a[k]["error_seconds"]) <= 600 for k in keys),
               second_within_ten=sum(abs(b[k]["error_seconds"]) <= 600 for k in keys))
    by_date = defaultdict(list)
    for key in keys:
        by_date[a[key]["departure"][:10]].append(delta[key])
    days = sorted(by_date)
    out["scored_dates"] = len(days)
    if len(days) >= 3:
        rng = random.Random(20261201)
        samples = []
        for _ in range(2000):
            draws = rng.choices(days, k=len(days))
            samples.append(mean(d for day in draws for d in by_date[day]))
        out["exploratory_date_bootstrap_95pct_difference_min"] = [
            round(quantile(samples, p), 2) for p in (.025, .975)]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    folder = args.folder
    manifest = {row["id"]: row for row in json.loads((folder / "submitted/cases.json").read_bytes())}
    reports = {}
    for method, field in (("strict", "results"), ("same_vehicle_branch_sensitivity", "trace_resolved_results")):
        arms = {name: load_arm(folder / name, manifest, field) for name in ("submitted", "candidate")}
        for cohort in sorted({c.get("cohort", "all") for c in manifest.values()}):
            cohort_result = {}
            reports.setdefault(method, {})[cohort] = cohort_result
            subsets = {arm: {k: r for k, r in rows.items() if manifest[k].get("cohort", "all") == cohort}
                       for arm, rows in arms.items()}
            for arm, rows in subsets.items():
                values = list(rows.values())
                cohort_result[arm] = {"all": summarize(values),
                                      "first_bus_itineraries": sum(r["buses"] > 0 for r in values),
                                      "first_offers_with_multiple_routes": sum(r["group_offered"] for r in values),
                                      "first_offers_with_historical_wait": sum(r["historical_wait_offered"] for r in values),
                                      "by_band": {b: summarize([r for r in values if r["band"] == b])
                                                  for b in sorted({r["band"] for r in values})},
                                      "by_bus_count": {str(n): summarize([r for r in values if r["buses"] == n])
                                                       for n in sorted({r["buses"] for r in values})}}
            cohort_result["paired"] = paired(subsets["submitted"], subsets["candidate"])
        if method == "strict":
            review = [{"arm": arm, "cohort": manifest[k].get("cohort", "all"), **r}
                      for arm, rows in arms.items() for k, r in rows.items()]
            with (folder / "paired-audit.csv").open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in review for k in r)))
                writer.writeheader()
                writer.writerows(review)
    (folder / "comparison.json").write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v["paired"] for k, v in reports["strict"].items()}, indent=2))


if __name__ == "__main__":
    main()
