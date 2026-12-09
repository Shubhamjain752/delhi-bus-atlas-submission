"""Compare the running planner with the saved first choices, including unresolved searches."""
import argparse
from datetime import datetime
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from tools.transfer_risk_study import DOC, atlas_plan, cases, forecasts


def check(base, diagnostic, sample):
    requests = cases(diagnostic)
    filename = "transfer-rechecks.jsonl.gz" if diagnostic else "transfer-forecasts.jsonl.gz"
    saved = forecasts(DOC / filename, requests)
    checked = 0
    for i, case in enumerate(requests):
        key = case["id"]
        expected, detail = saved[key, "new"]
        if sample and not diagnostic and not detail["switched"] and i % 19:
            continue
        params = {
            "from": case["origin"], "to": case["destination"], "depart": case["depart"],
            "limit": 5, "preference": "balanced", "max_transfers": 3,
            "max_walk_m": 1600, "allow_estimated_walks": "true",
        }
        with urlopen(base.rstrip("/") + "/journeys?" + urlencode(params), timeout=180) as response:
            data = json.load(response)
        first = next(iter(data["journeys"]), {})
        actual = atlas_plan(first, datetime.fromisoformat(case["depart"]))
        if actual != expected:
            raise ValueError(f"{key} returned different journey details")
        if (first.get("transfer_risk") or []) != detail["risk"]:
            raise ValueError(f"{key} returned different connection history")
        if bool(first.get("risk_comparison")) != bool(detail["switched"]):
            raise ValueError(f"{key} returned a different ranking decision")
        print(key, "matched", flush=True)
        checked += 1
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--sample", action="store_true",
                        help="Check the four earlier misses, all changed choices and every 19th new request")
    args = parser.parse_args()
    print(sum(check(args.url, group, args.sample) for group in (True, False)), "matched")
