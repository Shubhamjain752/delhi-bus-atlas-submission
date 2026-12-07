"""Check the 21 previously missing requests on a running Atlas, in both walking modes.

Use only historical synthetic points from the published test. Never request
device location, supply API keys or send the points to another route planner.
"""
import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from freeze_december_panel import atlas_plan


def fetch(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=180) as response:
                return json.load(response)
        except (HTTPError, URLError, TimeoutError) as error:
            if (isinstance(error, HTTPError) and error.code < 500) or attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def verify(base, case):
    estimated = case["arm"] == "opt_in"
    query = {"from": case["origin"], "to": case["destination"], "depart": case["depart"],
             "preference": "balanced", "limit": 5, "max_transfers": 3,
             "allow_estimated_walks": str(estimated).lower()}
    result = fetch(base.rstrip("/") + "/journeys?" + urlencode(query))
    journeys = result["journeys"]
    actual = atlas_plan(next(iter(journeys), None), datetime.fromisoformat(case["depart"]))
    expected = json.loads(case["plan"] or "null")
    if actual != expected:
        raise ValueError(f"{case['id']} {case['arm']}: first journey differs from the saved forecast")
    if result["limits"]["max_transfers"] != 3:
        raise ValueError("Wrong change limit")
    for journey in journeys:
        for step in journey["legs"]:
            if step.get("estimated") and (not estimated or not step.get("warning") or step.get("geometry")):
                raise ValueError("Missing walk presented without a warning, with directions or without consent")
    if actual:
        return "complete plan"
    if result.get("nearby_alighting_option"):
        return "check final walk"
    if result.get("nearby_stop_service"):
        return "stops only"
    return "none"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="Base URL of the running planner")
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / "docs/december-cases.csv"
    with path.open(encoding="utf8", newline="") as stream:
        rows = [r for r in csv.DictReader(stream) if r["sample"] == "diagnostic"]
    shorter = {r["id"] for r in rows if r["arm"] == "raftaar" and int(r["changes"]) < 2}
    checks = [r for r in rows if r["arm"] in {"current", "opt_in"}]
    if len(shorter) != 15 or len({(r["id"],r["arm"]) for r in checks}) != 42:
        raise ValueError("Expected 21 requests with both walking modes")
    counts = Counter()
    for case in checks:
        outcome = verify(args.base, case)
        group = "15 walk cases" if case["id"] in shorter else "6 two-change cases"
        counts[group,case["arm"],outcome] += 1
        print(case["id"], case["arm"], outcome, flush=True)
    for key in sorted(counts):
        print(*key, counts[key], sep=" | ")
    expected = Counter({"complete plan": 2, "check final walk": 3, "stops only": 10})
    observed = {outcome:n for (group,arm,outcome),n in counts.items()
                if group == "15 walk cases" and arm == "current"}
    if observed != expected:
        raise ValueError("Incomplete directions have changed")
    print("All 42 first choices agree with the saved forecasts.")


if __name__ == "__main__":
    main()
