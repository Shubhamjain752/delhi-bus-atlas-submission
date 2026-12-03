"""Recalculate paired comparisons from the nearby-stop replay ledger."""

import argparse
import csv
from datetime import datetime
from pathlib import Path
from statistics import mean


LEDGER = Path(__file__).resolve().parents[1] / "docs/nearby-stop-replay.csv"
PLANNERS = ("previous", "revised", "Raftaar")


def seconds(stamp):
    return datetime.fromisoformat(stamp).timestamp()


def check_error(row, metric):
    if metric == "pickup":
        start, end = row["pickup_from"], row["pickup_until"]
        prediction = row["predicted_pickup"]
    else:
        start, end = row["simulated_finish_from"], row["simulated_finish_until"]
        prediction = row["predicted_arrival"]
    stored = row[metric + "_error_s"]
    if not stored:
        assert not start and not end
        return
    assert seconds(start) <= seconds(end)
    error = seconds(prediction) - (seconds(start) + seconds(end)) / 2
    assert abs(error - float(stored)) < 0.01, row["case"]


def load_cases(path):
    cases = {}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            check_error(row, "pickup")
            check_error(row, "finish")
            case = cases.setdefault(row["case"], {})
            assert row["planner"] not in case
            case[row["planner"]] = row
    for case in cases.values():
        assert set(case) == set(PLANNERS)
        for field in ("depart", "origin", "destination", "new_pair"):
            assert len({row[field] for row in case.values()}) == 1
    return cases


def compare(cases, names, metric):
    field = metric + "_error_s"
    shared = [case for case in cases if all(case[name][field] for name in names)]
    if not shared:
        return
    errors = [[abs(float(case[name][field])) for case in shared] for name in names]
    print(metric, len(shared), "mean absolute error (min)",
          ", ".join(f"{name} {mean(values)/60:.2f}" for name, values in zip(names, errors)))
    if len(names) != 2:
        return
    wins = sum(x < y for x, y in zip(*errors))
    losses = sum(x > y for x, y in zip(*errors))
    print("  Revised forecast closer / farther / tied", wins, losses, len(shared)-wins-losses)
    if metric == "finish":
        def earlier(a, b):
            return sum(seconds(c[a]["simulated_finish_until"]) < seconds(c[b]["simulated_finish_from"])
                       for c in shared)
        wins = earlier(*names)
        losses = earlier(*reversed(names))
        print("  Revised journey earlier / later / overlapping", wins, losses, len(shared)-wins-losses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--new-pairs", action="store_true", help="Keep one request per previously unused pair")
    args = parser.parse_args()
    cases = [c for c in load_cases(LEDGER).values() if not args.new_pairs or c["revised"]["new_pair"] == "1"]
    dates = sorted({c["revised"]["depart"][:10] for c in cases})
    for day in dates + [""]:
        selected = [c for c in cases if c["revised"]["depart"].startswith(day)]
        print(day or "Combined", len(selected), "requests")
        for metric in ("pickup", "finish"):
            for names in (PLANNERS, ("revised", "previous"), ("revised", "Raftaar")):
                compare(selected, names, metric)


if __name__ == "__main__":
    main()
