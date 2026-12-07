"""Audit the public comparison without access to GPS archives or either planner."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.december_panel import REGISTRATION, aggregate_rows, epoch, summarise, validate, walking
from tools.freeze_december_panel import ARMS, LOCK, dumps, requests


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def text_hash(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check(r):
    """Check arithmetic and trace consistency. The presence/order of buses needs raw data."""
    if not r["plan"]:
        require(r["status"] == "no_bus_plan" and not r["pickup_error_s"] and not r["finish_error_s"],
                "A missing plan has a score")
        return
    j = json.loads(r["plan"])
    trace = json.loads(r["trace"])
    start = epoch(r["depart"])
    horizon = min(start + 14400, epoch("2026-12-03T07:34:39+05:30"))
    require(int(r["horizon_s"]) == horizon - start, "Wrong observation horizon")
    require(walking(j) == r["walk_basis"], "Walk evidence mismatch")
    require(len(j["legs"]) == len(j["transfer_walks"]) + 1 == int(r["changes"]) + 1, "Missing change walk")
    require(json.loads(r["transfer_walks"]) == j["transfer_walks"], "Transfer totals differ")
    walks = [sum(w["seconds"] for w in part) for part in j["walks"]]
    require(walks == [j["access_walk_seconds"], *j["transfer_walks"], j["egress_walk_seconds"]]
            and sum(walks) == int(r["walk_s"]) == j["walk_seconds"], "Walk ledger mismatch")
    require(j["arrival"] == r["forecast"] and j["pickup_prediction_s"] == int(r["pickup_prediction_s"]),
            "Forecast mismatch")
    require(0 < len(trace) <= len(j["legs"]), "Unexpected trace length")
    complete = r["status"] == "complete"
    valid_last = complete or r["status"] in ("same_bus_exit_unobserved", "bus_returned_to_boarding_stop_before_exit")
    pickup_scored = False
    for i, seen in enumerate(trace):
        leg = j["legs"][i]
        if i == 0:
            ready = [start + walks[0]] * 2
        else:
            ready = [trace[i-1]["alight_"+side] + walks[i] + 90 for side in ("lower", "upper")]
        require(ready == [seen["ready_lower"], seen["ready_upper"]], "Readiness mismatch")
        if i == len(trace)-1 and not valid_last and r["status"] != "connection_deadline_not_verified":
            break
        rid = seen["route_id"]
        alternatives = leg.get("exit_by_route", {})
        routes = [leg, *leg["boarding_routes"], *alternatives.values()]
        require(rid in {x["route_id"] for x in routes}, "Unadvertised boarding line")
        require(seen["board"] == leg["board"] and
                seen["alight"] == alternatives.get(rid, leg)["alight"], "Wrong boarding or exit platform")
        require(ready[1] <= seen["board_lower"] <= seen["board_upper"] <= horizon, "Invalid pickup interval")
        late = any(x["route_id"] == rid and x.get("board_by_for_connection")
                   and epoch(x["board_by_for_connection"]) < seen["board_upper"] for x in routes)
        require(late == (i == len(trace)-1 and r["status"] == "connection_deadline_not_verified"),
                "Connection deadline mismatch")
        if late:
            break
        if i == 0:
            lo, hi = seen["board_lower"]-start, seen["board_upper"]-start
            require((lo, hi) == (int(r["pickup_lo"]), int(r["pickup_hi"])), "Pickup bounds mismatch")
            require(float(r["pickup_error_s"]) == j["pickup_prediction_s"]-(lo+hi)/2, "Pickup error mismatch")
            pickup_scored = True
        if i < len(trace)-1 or complete:
            require(seen["board_upper"] <= seen["alight_lower"] <= seen["alight_upper"] <= horizon,
                    "Invalid exit interval")
    require(bool(r["pickup_error_s"]) == pickup_scored, "Unexpected pickup score")
    require(bool(r["finish_error_s"]) == complete, "Unexpected finish score")
    if complete:
        require(len(trace) == len(j["legs"]), "Missing final bus")
        last = trace[-1]
        branch = j["legs"][-1].get("exit_by_route", {}).get(last["route_id"])
        require(int(r["used_other_exit"]) == int(branch is not None), "Exit indicator mismatch")
        walk = branch["walk"] if branch else walks[-1]
        lo, hi = [last["alight_"+s] + walk - start for s in ("lower", "upper")]
        require((lo, hi) == (int(r["finish_lo"]), int(r["finish_hi"])), "Finish bounds mismatch")
        require(float(r["finish_error_s"]) == epoch(j["arrival"])-start-(lo+hi)/2, "Finish error mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=Path, default=ROOT/"docs")
    d = parser.parse_args().docs
    cases = requests(d/"december-requests.csv")
    src = d/"december-cases.csv"
    with src.open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    validate(rows, cases)
    inputs = json.loads((d/"december-inputs.json").read_bytes())
    require(inputs["requests_sha256"] == LOCK, "Request hash mismatch")
    require(inputs["registration_sha256"] == REGISTRATION, "Registration record mismatch")
    for name, expected in REGISTRATION.items():
        path = (ROOT/"tools" if name.endswith(".py") else d)/name
        require(text_hash(path) == expected, f"Registration hash mismatch for {name}")
    require(inputs["cases_sha256"] == text_hash(src), "Public case hash mismatch")
    by_key = {(r["id"], r["arm"]):r for r in rows}
    for arm in ARMS:
        frozen = hashlib.sha256()
        for c in cases:
            r = by_key[c["id"], arm]
            try:
                check(r)
            except Exception as exc:
                raise ValueError(f"{arm} {c['id']} failed verification") from exc
            original = dict(c, arm=arm, plan=json.loads(r["plan"]) if r["plan"] else None,
                            other_exits=int(r["other_exit_suggestions"]), option_count=int(r["option_count"]),
                            walk_only=bool(int(r["walk_only"])))
            frozen.update((dumps(original)+"\n").encode())
        require(frozen.hexdigest() == inputs["forecasts"][arm]["sha256"], "Original forecast hash mismatch")
    with (d/"december-summary.csv").open(encoding="utf8", newline="") as f:
        supplied = list(csv.DictReader(f))
    computed = [{k:str(v) for k,v in r.items()} for r in aggregate_rows(summarise(rows))]
    require(supplied == computed, "Published aggregate statistics differ from the case rows")
    print(len(rows), "public rows agree with all four forecast hashes, the scoring arithmetic and the summary.")


if __name__ == "__main__":
    main()
