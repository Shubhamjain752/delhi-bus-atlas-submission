"""Replay frozen Atlas journey choices against dated GPS platform entries.

Walking times are those issued by the planner. The outcome is a simulation
using the first *observed* qualifying bus after each walk, including at a
transfer. An earlier pickup with no trace at the exit censors the journey.
"""
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from heapq import merge
import json
from pathlib import Path
import sys
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.score_simulated_rides import eligible_path, epoch
from transit.eta import IST
from transit.router import Router


class Visit(NamedTuple):
    track: int
    lower: int
    upper: int
    minute: int


def eligible_lines(leg):
    """Score precisely the route IDs the rider was told they could board."""
    ids = {int(leg["route_id"])}
    ids.update(int(item["route_id"]) for item in leg.get("boarding_routes", []))
    ids.update(int(route) for route in leg.get("exit_by_route", {}))
    return sorted(ids)


def observation_keys(leg):
    for route in eligible_lines(leg):
        branch = leg.get("exit_by_route", {}).get(str(route), {})
        yield route, int(leg["board"])
        yield route, int(branch.get("alight", leg["alight"]))


def arrivals_by_time(visits, routes, board):
    def tagged(route):
        return ((hit, route) for hit in visits.get((route, board), ()))
    return merge(*(tagged(r) for r in routes), key=lambda pair: pair[0].upper)


def read_visits(path, wanted):
    """Read only forecast platforms into Python objects; indices are private."""
    visits = defaultdict(list)
    with np.load(path, allow_pickle=False) as source:
        keys = source['route'].astype('int64') * (2**32) + source['stop']
        keep = np.flatnonzero(np.isin(keys, [r * (2**32) + s for r, s in wanted]))
        track, lower, upper, minute = [source[x][keep].tolist() for x in ('track','lower','upper','minute')]
        for key, hit in zip(keys[keep].tolist(), zip(track, lower, upper, minute)):
            visits[divmod(key, 2**32)].append(Visit(*hit))
    for hits in visits.values():
        hits.sort(key=lambda h: h.upper)
    return visits


def branch_checker(router, day):
    by_route = defaultdict(list)
    for pattern in router.patterns:
        by_route[pattern.route].append(pattern)
    @lru_cache(maxsize=65536)
    def check(route, board, alight, minute, early):
        active = set(router._active(day))
        if early:
            active.update(router._active(day - timedelta(days=1)))
        patterns = [p for p in by_route[str(route)] if p.service in active]
        raw = f'{route}_{minute // 60:02}_{minute % 60:02}' if minute >= 0 else ''
        return eligible_path(patterns, (str(route), '', raw, ''), str(board), str(alight), {})
    return check


def follow(journey, visits, start, horizon, check, margin=90, allow_traced_branch=False):
    ready_lo = ready_hi = start + journey['access_walk_seconds']
    report = {'legs': []}
    for i, leg in enumerate(journey['legs']):
        if i:
            walk = (journey['transfer_walks'][i-1] if 'transfer_walks' in journey
                    else journey['transfer_walk_seconds'])
            ready_lo += walk + margin
            ready_hi += walk + margin
        route, board, alight = (int(leg[k]) for k in ('route_id','board','alight'))
        rec = {'route_id': str(route), 'board': str(board), 'alight': str(alight),
               'ready_lower': ready_lo, 'ready_upper': ready_hi}
        report['legs'].append(rec)
        routes = eligible_lines(leg)
        if len(routes) > 1:
            rec["eligible_route_ids"] = list(map(str, routes))
        selected = []
        for hit, actual_route in arrivals_by_time(visits, routes, board):
            if hit.upper < ready_lo:
                continue
            if hit.upper > horizon:
                break
            # If its first fix has no previous point, its time at the stop
            # is unknown. It can censor a trip but never confirms a pickup.
            if selected and hit.lower and hit.lower > selected[0][0].upper:
                if hit.upper > selected[0][0].upper + 120:
                    break
                continue
            early = datetime.fromtimestamp(hit.upper, IST).hour < 4
            option = leg.get("exit_by_route", {}).get(str(actual_route), {})
            branch = check(actual_route, board, int(option.get("alight", alight)), hit.minute, early)
            if branch == 'cannot_board':
                continue
            if selected and hit.track == selected[0][0].track:
                continue
            if selected and not hit.lower and hit.upper > selected[0][0].upper:
                # A later first fix at a pole has no entry bracket. It cannot
                # be ordered against the first trace if they are very close.
                if hit.upper > selected[0][0].upper + 120:
                    break
            selected.append((hit, branch, actual_route))
            if len(selected) == 2:
                break
        if not selected:
            return {**report, 'status': 'no_witnessed_pickup_within_horizon'}
        first, branch, route = selected[0]
        option = leg.get("exit_by_route", {}).get(str(route))
        if option:
            assert i == len(journey["legs"])-1
            alight = int(option["alight"])
            rec.update(alight=str(alight), exit_walk_seconds=option["walk"])
        rec["route_id"] = str(route)
        boards = visits.get((route, board), ())
        rec.update(board_lower=first.lower or None, board_upper=first.upper)
        if not first.lower:
            return {**report, 'status': 'pickup_seen_without_approach'}
        if first.lower < ready_hi:
            return {**report, 'status': 'readiness_overlaps_pickup_interval'}
        if len(selected) > 1:
            return {**report, 'status': 'first_bus_order_uncertain'}
        if branch == 'ambiguous' and not allow_traced_branch:
            return {**report, 'status': 'first_bus_branch_uncertain'}
        observed_exit = next((h for h in visits.get((route, alight), ())
                              if h.track == first.track and h.lower >= first.upper and h.upper <= horizon), None)
        if observed_exit is None:
            return {**report, 'status': 'same_bus_exit_unobserved'}
        if any(h.track == first.track and first.upper + 120 < h.upper < observed_exit.upper for h in boards):
            return {**report, 'status': 'bus_returned_to_boarding_stop_before_exit'}
        rec.update(alight_lower=observed_exit.lower, alight_upper=observed_exit.upper)
        if branch == 'ambiguous':
            rec['branch_resolved_by_same_track_exit'] = True
        ready_lo, ready_hi = observed_exit.lower, observed_exit.upper
    last_walk = report['legs'][-1].get('exit_walk_seconds', journey['egress_walk_seconds'])
    finish_lo, finish_hi = ready_lo + last_walk, ready_hi + last_walk
    middle = (finish_lo + finish_hi) / 2
    return {**report, 'status': 'complete', 'arrival_lower': finish_lo, 'arrival_upper': finish_hi,
            'arrival_midpoint': middle, 'simulated_seconds': middle - start,
            'forecast_error_seconds': epoch(journey['arrival']) - middle}


def score(rows, index_dir, router, horizon_hours, margin):
    dated = defaultdict(list)
    for case in rows:
        day = datetime.fromtimestamp(epoch(case['depart']), IST).date()
        dated[day].append(case)
    for day, cases in sorted(dated.items()):
        wanted = {key for case in cases for j in case['journeys']
                  for leg in j['legs'] for key in observation_keys(leg)}
        visits = read_visits(index_dir/(day.isoformat() + '.npz'), wanted)
        check = branch_checker(router, day)
        midnight_after = int(datetime.combine(day + timedelta(days=1), datetime.min.time(), IST).timestamp())
        for case in cases:
            start = epoch(case['depart'])
            horizon = min(start + horizon_hours * 3600, midnight_after - 1)
            results, trace_resolved = [], []
            for rank, journey in enumerate(case['journeys'], 1):
                if not journey['legs']:
                    results.append({'rank': rank, 'status': 'no_bus_legs', 'legs': []})
                    trace_resolved.append(results[-1])
                    continue
                outcome = follow(journey, visits, start, horizon, check, margin)
                results.append({'rank': rank, **outcome})
                if outcome['status'] == 'first_bus_branch_uncertain':
                    # Secondary question, added after inspecting day one: did
                    # this same first bus physically reach the exit despite
                    # its branch being unclear before boarding?
                    outcome = follow(journey, visits, start, horizon, check, margin, allow_traced_branch=True)
                trace_resolved.append({'rank': rank, **outcome})
            yield {'id': case['id'], 'depart': case['depart'], 'horizon_epoch': horizon, 'results': results,
                   'trace_resolved_results': trace_resolved}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('forecasts', type=Path)
    p.add_argument('index', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--days', nargs='+', type=date.fromisoformat)
    p.add_argument('--horizon-hours', type=int, default=4)
    p.add_argument('--transfer-margin-seconds', type=int, default=90)
    args = p.parse_args()
    if not 1 <= args.horizon_hours <= 24 or args.transfer_margin_seconds < 0:
        p.error('Specify a 1–24 hour horizon and a nonnegative transfer margin')
    source = [json.loads(line) for line in args.forecasts.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if args.days:
        source = [c for c in source if datetime.fromtimestamp(epoch(c['depart']), IST).date() in args.days]
    router = Router(ROOT/'delhi_buses_static_gtfs_v1.zip', ROOT/'data', None, None)
    temp = args.output.with_suffix(args.output.suffix + '.pending')
    with temp.open('w', encoding='utf-8') as out:
        for result in score(source, args.index, router, args.horizon_hours, args.transfer_margin_seconds):
            out.write(json.dumps(result, separators=(',', ':'), allow_nan=False) + '\n')
    temp.replace(args.output)


if __name__ == '__main__':
    main()
