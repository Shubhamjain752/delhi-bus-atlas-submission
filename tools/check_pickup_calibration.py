"""Test whether October pickup errors predict December errors. No GPS from December enters the fit."""
from collections import defaultdict
import csv
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from summarize_nearby_replay import load_cases

DOCS = Path(__file__).resolve().parents[1] / "docs"


def platform(row):
    return row["platforms"].split(" to ", 1)[0]


def lines(row):
    return set(row["lines"].split(" | ")[0].split("/"))


def classify(a, b):
    if platform(a) != platform(b):
        return "Different boarding platforms"
    if lines(a) != lines(b):
        return "Same platform, different lines"
    return "Same platform and lines"


def compare(rows, field):
    a, b = zip(*[(abs(float(x[field])), abs(float(y[field]))) for x, y in rows])
    print(f"{len(rows)} paired | mean absolute minutes {mean(a)/60:.2f} vs {mean(b)/60:.2f}"
          f" | within ten minutes {sum(v <= 600 for v in a)} vs {sum(v <= 600 for v in b)}")


def seconds(stamp):
    return datetime.fromisoformat(stamp).timestamp()


def main():
    current = load_cases(DOCS / "wait-comparison.csv")
    earlier = load_cases(DOCS / "nearby-stop-replay.csv")
    paired = [(c["Atlas"], c["Raftaar"]) for c in current.values()]
    pickups = [(a, b) for a, b in paired if a["pickup_error_s"] and b["pickup_error_s"]]
    print("Atlas vs Raftaar")
    compare(pickups, "pickup_error_s")
    compare([(a, b) for a, b in paired if a["finish_error_s"] and b["finish_error_s"]], "finish_error_s")
    for group in (lambda a, b: a["kind"], classify):
        parts = defaultdict(list)
        for a, b in pickups:
            parts[group(a, b)].append((a, b))
        for label, rows in sorted(parts.items()):
            print(label)
            compare(rows, "pickup_error_s")

    # A single shift learned by minimising absolute error on earlier mornings.
    # Only adjust the first pickup for this diagnostic. An actual itinerary
    # would need to be replanned to ensure each onward connection still works.
    train = [c["revised"] for c in earlier.values()] + [a for a, b in paired]
    train = [r for r in train if r["depart"].startswith("2026-10-") and r["pickup_error_s"]]
    test = [(a, b) for a, b in pickups if a["depart"].startswith("2026-12-")]
    assert max(r["depart"] for r in train) < min(a["depart"] for a, b in test)
    shift = -median(float(r["pickup_error_s"]) for r in train)
    errors = []
    for a, b in test:
        ready = seconds(a["depart"]) + int(a["first_walk_s"])
        predicted = seconds(a["predicted_pickup"])
        adjusted = max(ready, predicted + shift)
        before = float(a["pickup_error_s"])
        errors.append((abs(before), abs(before + adjusted - predicted), abs(float(b["pickup_error_s"]))))
    print(f"October observations {len(train)}, signed adjustment {shift:.1f} seconds")
    print(f"December paired pickups {len(test)}. Atlas, adjusted Atlas, Raftaar")
    for column in zip(*errors):
        print(f"mean absolute error {mean(column)/60:.2f} min, within ten {sum(v<=600 for v in column)}")
    print("Improved / worse", sum(a>b for a,b,_ in errors), sum(a<b for a,b,_ in errors))
    # Keep the learnt offset fixed when testing the independent request generator.
    with (DOCS / "promon-december.csv").open(encoding="utf8", newline="") as source:
        late = [row for row in csv.DictReader(source) if row["cohort"] == "october" and row["pickup_error_s"]]
    assert max(r["depart"] for r in train) < min(r["depart"] for r in late)
    assert shift >= 0, "For an earlier prediction, check the passenger's walk first"
    print("Atlas on Promon October requests, pickup only", len(late))
    before = [float(row["pickup_error_s"]) for row in late]
    for delta in (0, shift):
        e = [abs(v + delta) for v in before]
        print(f"shift {delta:.1f} seconds, mean absolute error {mean(e)/60:.2f} min,"
              f" within ten {sum(v <= 600 for v in e)}")
    print("Improved / worse", sum(abs(v+shift)<abs(v) for v in before),
          sum(abs(v+shift)>abs(v) for v in before))

    # Compare on the intersection. Rounding to whole seconds avoids treating
    # different CSV precisions for the same prediction as a win.
    with (DOCS / "promon-december.csv").open(encoding="utf8", newline="") as source:
        final = {r["pair"]: r for r in csv.DictReader(source) if r["cohort"] == "october"}
    for filename in ("promon-baseline-journey-times.csv", "promon-journey-times.csv"):
        with (DOCS / filename).open(encoding="utf8", newline="") as source:
            old = {r["pair"]: r for r in csv.DictReader(source) if r["cohort"] == "october"}
        assert set(old) == set(final)
        assert all(old[k][f] == final[k][f] for k in old for f in ("origin_coord", "destination_coord", "depart"))
        for past, now in (("deadline_safe_first_pickup_error_minutes", "pickup_error_s"),
                          ("deadline_safe_arrival_error_minutes", "deadline_checked_error_seconds")):
            pairs = [(abs(float(old[k][past])) * 60, abs(float(final[k][now])))
                     for k in old if old[k][past] and final[k][now]]
            print(filename, now, len(pairs), "old / current minutes",
                  *(round(mean(column)/60, 2) for column in zip(*pairs)),
                  "improved / worse / tied", sum(round(a)>round(b) for a,b in pairs),
                  sum(round(a)<round(b) for a,b in pairs), sum(round(a)==round(b) for a,b in pairs))


if __name__ == "__main__":
    main()
