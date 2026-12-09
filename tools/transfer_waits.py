"""Secondary check of time to the next observed bus. Never treats a missing bus as a zero wait."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
from statistics import median

from tools.december_panel import score_one
from tools.transfer_risk_study import ARMS, DOC, FEED, ROOT, cases, change, evidence_file, forecasts, read


def late_change(row, plan):
    """Could the first pickup alone exhaust the time available for the printed ride?"""
    if not row["pickup_lo_s"] or not row["pickup_hi_s"]:
        return "unknown pickup"
    first, onward = plan["legs"][:2]
    ride = datetime.fromisoformat(first["arrival"]) - datetime.fromisoformat(first["departure"])
    deadline = datetime.fromisoformat(onward["departure"]) - datetime.fromisoformat(row["depart"])
    last = deadline.total_seconds() - ride.total_seconds() - plan["transfer_walks"][0] - 90
    if float(row["pickup_lo_s"]) > last:
        return "pickup alone too late"
    if float(row["pickup_hi_s"]) <= last:
        return "needed longer ride to explain miss"
    return "pickup interval straddles cutoff"


def explain():
    saved = forecasts(DOC / "transfer-forecasts.jsonl.gz", cases(False))
    counts = Counter()
    for row in read(DOC / "transfer-results.csv"):
        if row["planner"] == "new" and change(row) == "late":
            plan = saved[row["id"], "new"][0]
            cause = late_change(row, plan)
            counts[cause] += 1
            print(row["id"], cause)
    print(dict(counts))


def first_wait(trace, status, walk):
    """Range in seconds after the transfer walk and the same 90 s used for routing.

    The strict scorer retains the last attempted pickup even if its identity
    or order is ambiguous. Only use a second pickup when it passed that check.
    """
    if len(trace) < 2 or status == "connection_deadline_not_verified":
        return None
    if len(trace) == 2 and status not in {
        "complete", "same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit"
    }:
        return None
    first, second = trace[:2]
    lo = second["board_lower"] - first["alight_upper"] - walk - 90
    hi = second["board_upper"] - first["alight_lower"] - walk - 90
    if not 0 <= lo <= hi:
        raise ValueError("A transfer must follow the arrival, walk and boarding allowance")
    return lo, hi


def score(args):
    from tools.score_heldout_journeys import Router, branch_checker, observation_keys, read_visits

    requests = cases(False)
    saved = forecasts(DOC / "transfer-forecasts.jsonl.gz", requests)
    router = Router(ROOT / FEED, ROOT / "data", None, None)
    results = []
    for day in sorted({r["depart"][:10] for r in requests}):
        selected = [r for r in requests if r["depart"].startswith(day)]
        folder = {"10": args.october, "11": args.november, "12": args.december}[day[5:7]]
        index, end = evidence_file(folder, day, selected)
        plans = [saved[r["id"], a][0] for r in selected for a in ARMS]
        visits = read_visits(index, {k for p in plans if p for leg in p["legs"] for k in observation_keys(leg)})
        check = branch_checker(router, datetime.fromisoformat(day).date())
        for case in selected:
            for arm in ARMS:
                plan = saved[case["id"], arm][0]
                if not plan or len(plan["legs"]) < 2:
                    continue
                r = score_one(case, arm, plan, visits, end, check)
                wait = first_wait(json.loads(r["trace"] or "[]"), r["status"], plan["transfer_walks"][0])
                lo, hi = wait if wait else ("", "")
                results.append(dict(id=case["id"], planner=arm, status=r["status"],
                                    wait_low_s=lo, wait_high_s=hi))
        print("Checked", day, flush=True)
    with args.output.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=results[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)


def summary(path):
    rows = read(path)
    times = {}
    for arm in ARMS:
        subset = [r for r in rows if r["planner"] == arm]
        values = {r["id"]: (int(r["wait_low_s"]) + int(r["wait_high_s"])) / 120
                  for r in subset if r["wait_low_s"] != ""}
        times[arm] = values
        print(arm, "with changes", len(subset), "known", len(values),
              "median minutes", round(median(values.values()), 2) if values else None)
    for arms in [ARMS[1:], ("old", "new"), ("new", "raftaar"), ("new", "promon")]:
        shared = set.intersection(*(set(times[a]) for a in arms))
        print(arms, "shared", len(shared), "median minutes",
              [round(median(times[a][i] for i in shared), 2) for a in arms] if shared else [])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("score")
    s.add_argument("output", type=Path)
    for name in ("october", "november", "december"):
        s.add_argument("--" + name, type=Path, required=True)
    sub.add_parser("summary").add_argument("results", type=Path)
    sub.add_parser("explain", help="Check the first pickups on the remaining late changes")
    args = parser.parse_args()
    if args.command == "score":
        score(args)
    elif args.command == "explain":
        explain()
    else:
        summary(args.results)
