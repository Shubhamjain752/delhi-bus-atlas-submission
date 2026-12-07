"""Reproduce the first-choice comparison with the conservative GPS passage check.

Run from the repository root with python -m tools.boarding_stop_panel --help.
Keep predictions separate from later GPS. The comparison never changes a forecast.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
from statistics import mean, median

from tools.freeze_december_panel import FEED, build

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "docs" / "boarding-stop-requests.csv"


def requests():
    with PANEL.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 168 or len({r["id"] for r in rows}) != 168:
        raise ValueError("Expected 168 distinct requests")
    return rows


def forecast(args):
    # Use the same forecast adapter in both checkouts, including the old trip
    # date as the information cutoff. Do not silently load today's model.
    meta, predict = build(args.planner, args.checkout.resolve(), ROOT / FEED, {})
    with args.output.open("x", encoding="utf8") as out:
        for row in requests():
            t = datetime.fromisoformat(row["depart"])
            prediction = predict(row, t)
            print(json.dumps(dict(case=row, plan=prediction["plan"]), allow_nan=False), file=out, flush=True)
    meta["sha256"] = hashlib.sha256(args.output.read_bytes()).hexdigest()
    args.output.with_suffix(".manifest.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf8")


def score(args):
    from tools.december_panel import score_one
    from tools.score_heldout_journeys import Router, branch_checker, observation_keys, read_visits
    rows = [json.loads(line) for line in args.forecasts.read_text(encoding="utf8").splitlines()]
    if [r["case"] for r in rows] != requests():
        raise ValueError("Forecasts must contain every registered request in order")
    router = Router(ROOT / FEED, ROOT / "data", None, None)
    with args.output.open("x", encoding="utf8") as out:
        for d in sorted({r["case"]["depart"][:10] for r in rows}):
            batch = [r for r in rows if r["case"]["depart"].startswith(d)]
            wanted = {key for r in batch if r["plan"] for leg in r["plan"]["legs"]
                      for key in observation_keys(leg)}
            visits = read_visits(args.passages / f"{d}.npz", wanted)
            end = datetime.fromisoformat(d + "T23:59:59+05:30")
            check = branch_checker(router, end.date())
            for r in batch:
                x = score_one(r["case"], "first", r["plan"], visits, end.timestamp(), check)
                keys = ("id", "status", "pickup_error_s", "finish_error_s")
                print(json.dumps({k:x[k] for k in keys} | {"planned":bool(r["plan"])}), file=out)


def paired(left, right, key):
    pairs = [(abs(float(left[i][key])), abs(float(right[i][key]))) for i in left
             if left[i][key] not in ("", None) and right[i][key] not in ("", None)]
    result = {"paired":len(pairs)}
    for name, rows, index in (("a",left,0), ("b",right,1)):
        errors = [p[index]/60 for p in pairs]
        result[name] = dict(planned=sum(r["planned"] for r in rows.values()),
                            scored=sum(r[key] not in ("", None) for r in rows.values()),
                            mean_minutes=mean(errors) if errors else None,
                            median_minutes=median(errors) if errors else None,
                            closer=sum(p[index]+.001 < p[1-index] for p in pairs))
    return result


def compare(args):
    def read(path):
        rows = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
        if [r["id"] for r in rows] != [r["id"] for r in requests()]:
            raise ValueError("Comparison needs the complete panel, including missing results")
        return {r["id"]:r for r in rows}
    a, b = read(args.a), read(args.b)
    print(json.dumps({k:paired(a,b,k+"_error_s") for k in ("pickup","finish")}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True)
    p = actions.add_parser("forecast")
    p.add_argument("output", type=Path)
    p.add_argument("--planner", choices=["current","raftaar"], default="current")
    p.add_argument("--checkout", type=Path, default=ROOT)
    p.set_defaults(run=forecast)
    p = actions.add_parser("score")
    p.add_argument("forecasts", type=Path)
    p.add_argument("passages", type=Path)
    p.add_argument("output", type=Path)
    p.set_defaults(run=score)
    p = actions.add_parser("compare")
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p.set_defaults(run=compare)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
