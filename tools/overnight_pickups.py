"""Isolate the wait. The passenger is already at the named stop for one route.

Choose questions from the timetable before opening GPS evidence. Never use a
missing sighting as a cancellation. Report the original and extended clocks on
the same cases, with the same fallback. See docs/first-bus-comparison.md.
"""
import argparse
from bisect import bisect_left
import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import random

from tools.freeze_december_panel import FEED

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))
TIMES = (0, 1, 2, 3, 9, 13)


def save(path, rows):
    with path.open("x", encoding="utf8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load(path):
    with path.open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def draw(args):
    from transit.router import Router
    rt = Router(ROOT/FEED, ROOT/"data", None, None)
    excluded = {(x["route"], x["stop"]) for x in load(args.exclude)} if args.exclude else set()
    rng = random.Random(812202749 if excluded else 812202699)
    minute = 45 if excluded else 15
    rows = []
    for day in range(25, 32):
        d = date(2026, 10, day)
        # Include buses still serving yesterday's schedule after midnight.
        table = {hour: {} for hour in TIMES}
        for offset in (-1, 0):
            active = rt._active(d + timedelta(days=offset))
            for p in rt.patterns:
                if p.service not in active:
                    continue
                for i, stop in enumerate(p.stops[:-1]):
                    if p.pickups[i]:
                        continue
                    shift = p.departures[i] + offset*86400
                    for hour in TIMES:
                        ready = hour*3600 + minute*60
                        j = bisect_left(p.starts, ready-shift)
                        if j == len(p.starts):
                            continue
                        wait = shift + p.starts[j] - ready
                        if wait <= 3600:
                            key = (p.route, stop)
                            table[hour][key] = min(wait, table[hour].get(key, 3601))
        for hour, candidates in table.items():
            t = datetime(2026, 10, day, hour, minute, tzinfo=IST)
            eligible = sorted(set(candidates) - excluded)
            count = min(len(eligible), 60 if excluded else 30)
            for route, stop in rng.sample(eligible, count):
                rows.append(dict(id=len(rows)+1, depart=t.isoformat(), route=route, stop=stop,
                                 timetable_s=candidates[route,stop]))
    save(args.output, rows)


def forecast(args):
    import numpy as np
    from transit.boarding_history import BoardingHistory
    from transit.common_lines import first_bus_forecast, pickup_outlook
    with np.load(ROOT/"data"/"boarding-history.npz") as store:
        history = BoardingHistory(store)
    rows = load(args.requests)
    for r in rows:
        t = datetime.fromisoformat(r["depart"])
        days, cut = history.dates(t.date(), t.date())
        params = (history, days, cut, r["stop"], [r["route"]], t.hour*3600+t.minute*60)
        short = pickup_outlook(*params)
        long = first_bus_forecast(*params)
        early = short and short["median_wait_s"]
        r.update(short_s=early if early is not None else r["timetable_s"],
                 extended_s=long["wait_seconds"] if long else r["timetable_s"],
                 source=long["window_seconds"] if long else "schedule")
    save(args.output, rows)


def score(args):
    from tools.score_heldout_journeys import read_visits
    rows = load(args.predictions)
    for day in sorted({r["depart"][:10] for r in rows}):
        batch = [r for r in rows if r["depart"].startswith(day)]
        keys = {(int(r["route"]), int(r["stop"])) for r in batch}
        hits = read_visits(args.passages/(day+".npz"), keys)
        for r in batch:
            start = datetime.fromisoformat(r["depart"]).timestamp()
            records = hits[int(r["route"]),int(r["stop"])]
            # Skip any ambiguous passage straddling the start. All requests have
            # eight hours of observation before the end of their calendar date.
            hit = next((p for p in records if p.upper >= start), None)
            r["observed_s"] = ""
            if hit and start <= hit.lower and hit.upper <= start + 8*3600:
                r["observed_s"] = (hit.lower + hit.upper)/2 - start
    save(args.output, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(required=True)
    for name, fn, fields in (("draw", draw, ()), ("forecast", forecast, ("requests",)),
                             ("score", score, ("predictions", "passages"))):
        item = actions.add_parser(name)
        if name == "draw":
            item.add_argument("--exclude", type=Path, help="Exclude development route/stop pairs for the follow-up draw")
        for key in (*fields, "output"):
            item.add_argument(key, type=Path)
        item.set_defaults(run=fn)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
