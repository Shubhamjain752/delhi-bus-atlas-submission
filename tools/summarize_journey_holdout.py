"""Compare frozen Atlas first choices to held-out bus passages and write a review table."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
from statistics import mean, median

IST = timezone(timedelta(hours=5, minutes=30))


def read_rows(path):
    rows = [json.loads(l) for l in path.read_bytes().splitlines()]
    indexed = {r["id"]: r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate cases in {path}")
    return indexed


def quantile(values, q):
    a = sorted(values)
    pos = (len(a) - 1) * q
    i = int(pos)
    return a[i] + (pos - i) * (a[min(i + 1, len(a) - 1)] - a[i])


def clock(t):
    return datetime.fromtimestamp(t, IST).isoformat(timespec="seconds") if t is not None else None


def summarize(rows):
    status = Counter(r["status"] for r in rows)
    scored = [r for r in rows if r["status"] == "complete"]
    out = {"searched": len(rows), "offered": len(rows) - status["no_bus_option"], "complete": len(scored),
           "status_counts": dict(status)}
    first_errors = [r["first_board_error_seconds"] for r in rows if "first_board_error_seconds" in r]
    if first_errors:
        out["first_board"] = {"scorable": len(first_errors),
                              "median_signed_minutes": round(median(first_errors) / 60, 2),
                              "median_absolute_minutes": round(median(map(abs, first_errors)) / 60, 2),
                              "within_five_minutes": sum(abs(e) <= 300 for e in first_errors),
                              "later_than_forecast_by_over_ten_minutes": sum(e < -600 for e in first_errors)}
    transfers = [r for r in rows if "transfer_vs_planned_time" in r]
    if transfers:
        out["transfer_after_traced_first_leg"] = {
            "checked": len(transfers), **dict(Counter(r["transfer_vs_planned_time"] for r in transfers))}
    if not scored:
        return out
    errors = [r["error_seconds"] for r in scored]
    out.update(mean_absolute_minutes=round(mean(map(abs, errors)) / 60, 2),
               median_absolute_minutes=round(median(map(abs, errors)) / 60, 2),
               p90_absolute_minutes=round(quantile(list(map(abs, errors)), .9) / 60, 2),
               median_signed_minutes=round(median(errors) / 60, 2),
               within_ten_minutes=sum(abs(e) <= 600 for e in errors),
               over_ten_minutes_later_than_forecast=sum(e < -600 for e in errors),
               over_ten_minutes_earlier_than_forecast=sum(e > 600 for e in errors),
               median_extra_wait_minutes=round(median(r["extra_wait_seconds"] for r in scored) / 60, 2),
               median_extra_ride_minutes=round(median(r["extra_ride_seconds"] for r in scored) / 60, 2),
               mean_extra_wait_minutes=round(mean(r["extra_wait_seconds"] for r in scored) / 60, 2),
               mean_extra_ride_minutes=round(mean(r["extra_ride_seconds"] for r in scored) / 60, 2))
    return out


def journey_result(case, results):
    journeys = case["journeys"]
    if len(results) != len(journeys):
        raise ValueError(f"Options and scores differ for {case['id']}")
    j = journeys[0] if journeys else {}
    top = results[0] if results else {}
    legs = j.get("legs", [])
    row = dict(id=case["id"], departure=case["depart"], band=case["band"], kind=case["kind"], title=case["title"],
               origin=case["origin"], destination=case["destination"], options=len(results), buses=len(legs),
               routes=" → ".join(l["route"] for l in legs), forecast_arrival=j.get("arrival"),
               itinerary=" | ".join(f"{l['route_id']}/{l['board']}/{l['alight']}" for l in legs),
               predicted_walk_seconds=j.get("walk_seconds"), predicted_wait_seconds=j.get("wait_seconds"),
               predicted_ride_seconds=j.get("ride_seconds"), status=top.get("status", "no_bus_option"))
    intervals = top.get("legs", [])
    def midpoint(leg, key):
        return (leg[f"{key}_lower"] + leg[f"{key}_upper"]) / 2
    if intervals and intervals[0].get("board_lower") and (
            "alight_upper" in intervals[0] or row["status"] in
            {"same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit"}):
        first = midpoint(intervals[0], "board")
        row["first_board_error_seconds"] = datetime.fromisoformat(legs[0]["departure"]).timestamp() - first
        row["first_board_simulated"] = clock(first)
    if len(intervals) == 2 and "alight_upper" in intervals[0]:
        expected_bus = datetime.fromisoformat(legs[1]["departure"]).timestamp()
        transfer = intervals[1]
        row["transfer_vs_planned_time"] = ("ready_after_predicted_departure" if expected_bus < transfer["ready_lower"]
                                           else "ready_by_predicted_departure" if expected_bus >= transfer["ready_upper"]
                                           else "interval_overlaps_prediction")
    if row["status"] == "complete":
        ride = sum(midpoint(leg, "alight") - midpoint(leg, "board") for leg in intervals)
        wait = top["simulated_seconds"] - j["walk_seconds"] - ride
        row.update(sim_arrival=clock(top["arrival_midpoint"]), sim_arrival_epoch=top["arrival_midpoint"],
                   sim_arrival_earliest=clock(top["arrival_lower"]),
                   sim_arrival_latest=clock(top["arrival_upper"]), error_seconds=top["forecast_error_seconds"],
                   simulated_wait_seconds=round(wait, 1), simulated_ride_seconds=round(ride, 1),
                   extra_wait_seconds=round(wait - j["wait_seconds"], 1),
                   extra_ride_seconds=round(ride - j["ride_seconds"], 1))
    return row


def rank_summary(cases, scores):
    complete_all, partial = [], []
    for case in cases.values():
        results = scores[case["id"]]["results"]
        if len(results) < 2 or results[0]["status"] != "complete":
            continue
        complete = [r for r in results if r["status"] == "complete"]
        if len(complete) < 2:
            continue
        first = results[0]
        advance = first["arrival_midpoint"] - min(r["arrival_midpoint"] for r in complete)
        # A rival is strictly earlier only if its entire arrival interval precedes the first choice.
        clear = any(r["arrival_upper"] < first["arrival_lower"] for r in complete)
        sample = {"id": case["id"], "delay_to_best_visible_seconds": advance, "clearly_earlier_rival": clear}
        partial.append(sample)
        if len(complete) == len(results):
            complete_all.append(sample)

    def describe(sample):
        return dict(count=len(sample), earliest_or_tied_by_midpoint=sum(r["delay_to_best_visible_seconds"] == 0 for r in sample),
                    clearly_earlier_rival=sum(r["clearly_earlier_rival"] for r in sample),
                    rival_more_than_ten_minutes_earlier=sum(r["delay_to_best_visible_seconds"] > 600 for r in sample))
    return {"top_and_any_rival_complete": describe(partial), "all_returned_complete": describe(complete_all)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    args = ap.parse_args()
    folder = args.folder
    manifest = {c["id"]: c for c in json.loads((folder / "cases.json").read_bytes())}
    summary, arms = {}, {}
    for arm, suffix in (("Atlas", ""), ("Timetable", "-timetable")):
        cases = read_rows(folder / f"forecasts{suffix}.jsonl")
        scores = read_rows(folder / f"scores{suffix}.jsonl")
        if cases.keys() != scores.keys() or cases.keys() != manifest.keys():
            raise ValueError("Incomplete forecast or scoring ledger")
        rows = []
        for cid, case in cases.items():
            assert all(case[k] == v for k, v in manifest[cid].items())
            rows.append(journey_result(case, scores[cid]["results"]))
        arms[arm] = {r["id"]: r for r in rows}
        summary[arm] = {"all": summarize(rows), "ranking": rank_summary(cases, scores),
                        "by_bus_count": {str(k): summarize([r for r in rows if r["buses"] == k])
                                         for k in range(3)},
                        "by_departure_band": {k: summarize([r for r in rows if r["band"] == k])
                                              for k in sorted({r["band"] for r in rows})},
                        "by_sample": {k: summarize([r for r in rows if r["kind"] == k])
                                      for k in sorted({r["kind"] for r in rows})},
                        "fixed_corridors": {k: summarize([r for r in rows if r["title"] == k])
                                            for k in sorted({r["title"] for r in rows if r["title"]})}}
        if all("trace_resolved_results" in result for result in scores.values()):
            secondary = [journey_result(case, scores[k]["trace_resolved_results"]) for k, case in cases.items()]
            for primary, relaxed in zip(rows, secondary, strict=True):
                if primary["status"] == "complete" and relaxed.get("error_seconds") != primary["error_seconds"]:
                    raise ValueError("Branch sensitivity changed an already confirmed arrival")
            summary[arm]["branch_sensitivity"] = summarize(secondary)
        with (folder / f"case-results{suffix}.csv").open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            writer.writeheader()
            writer.writerows(rows)
    paired = [k for k in manifest if all(arm[k]["status"] == "complete" for arm in arms.values())]
    summary["paired"] = {name: summarize([arm[k] for k in paired]) for name, arm in arms.items()}
    same_itinerary = [k for k in paired if arms["Atlas"][k]["itinerary"] == arms["Timetable"][k]["itinerary"]
                      and arms["Atlas"][k]["predicted_walk_seconds"] == arms["Timetable"][k]["predicted_walk_seconds"]
                      and arms["Atlas"][k]["sim_arrival_epoch"] == arms["Timetable"][k]["sim_arrival_epoch"]]
    summary["paired_same_itinerary_and_outcome"] = {name: summarize([arm[k] for k in same_itinerary])
                                                   for name, arm in arms.items()}
    if paired:
        early = [arms["Timetable"][k]["sim_arrival_epoch"] - arms["Atlas"][k]["sim_arrival_epoch"] for k in paired]
        summary["paired"]["arrival_comparison"] = {"atlas_earlier": sum(d > 0 for d in early),
                                                  "same": early.count(0), "timetable_earlier": sum(d < 0 for d in early)}
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v.get("all", v) for k, v in summary.items()}, indent=2))


if __name__ == "__main__":
    main()
