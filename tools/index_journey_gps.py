"""Build a private daily stop-passage index from Delhi's October GPS archive.

An index row is a first fix within 45 m of a uniquely identifiable platform.
Rows carry a local continuous-track number, never a vehicle or provider trip ID.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from numba import njit, types
from numba.typed import Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.fleet_gps import FIX, reader
from tools.month_boarding_scan import ARCHIVE, archive_members, daily_database
from tools.month_eta_labels import CELL, GRID_SIDE, midnight
from tools.october_census import read_census
from tools.train_eta import boundary, open_db
from transit.schedule import cache_schedule


def platform_grid(schedule):
    """All stops on all published branches of each directed route."""
    by_route = defaultdict(set)
    with open_db(schedule) as db:
        points = {int(s): (lat, lon) for s, _, lat, lon in
                  json.loads(db.execute("SELECT value FROM metadata WHERE name='stops'").fetchone()[0])}
        for route, sequence in db.execute("SELECT DISTINCT route,stops FROM patterns"):
            by_route[int(route)].update(map(int, json.loads(sequence)))
    keys, slots, ids, coords = [], [], [], []
    for route, stops in by_route.items():
        for stop in sorted(stops):
            lat, lon = points[stop]
            row, col = int(np.floor((lat - 28) / CELL)), int(np.floor((lon - 76) / CELL))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    keys.append((route * GRID_SIDE + row + dy) * GRID_SIDE + col + dx)
                    slots.append(len(ids))
            ids.append(stop)
            coords.append((lat, lon))
    keys, slots = np.asarray(keys, dtype='i8'), np.asarray(slots, dtype='i4')
    order = np.argsort(keys, kind='stable')
    unique, starts = np.unique(keys[order], return_index=True)
    return unique, np.append(starts, len(order)), slots[order], np.array(ids), np.array(coords)


@njit
def platform(point, keys, starts, slots, ids, coords, radius_m=45):
    y = int(np.floor((point.lat - 28) / CELL))
    x = int(np.floor((point.lon - 76) / CELL))
    key = (point.route * GRID_SIDE + y) * GRID_SIDE + x
    k = np.searchsorted(keys, key)
    if k >= len(keys) or keys[k] != key:
        return -1
    best = next_best = 1e12
    winner = -1
    east = 111195 * np.cos(np.deg2rad(point.lat))
    for j in range(starts[k], starts[k + 1]):
        i = slots[j]
        dsq = ((point.lat - coords[i, 0]) * 111195)**2 + ((point.lon - coords[i, 1]) * east)**2
        if dsq < best:
            best, next_best, winner = dsq, best, ids[i]
        elif dsq < next_best:
            next_best = dsq
    return winner if best <= radius_m**2 and np.sqrt(next_best) - np.sqrt(best) >= 12 else -1


@njit
def identify(fixes, grid, states, counter, radius_m=45):
    events = np.empty((len(fixes), 6), dtype=np.int32)
    n = i = 0
    while i < len(fixes):
        p = fixes[i]
        j = i + 1
        conflict = False
        while j < len(fixes) and fixes[j].bus == p.bus and fixes[j].obs == p.obs:
            q = fixes[j]
            if q.route != p.route or q.trip != p.trip or q.lat != p.lat or q.lon != p.lon:
                conflict = True
            j += 1
        i = j
        if conflict:
            if p.bus in states:
                del states[p.bus]
            continue
        prev_time, prev_sid, track = -1, -1, -1
        lat7, lon7 = int(round(p.lat * 1e7)), int(round(p.lon * 1e7))
        if p.bus in states:
            obs, trip, route, old_lat, old_lon, sid, previous_track = states[p.bus]
            gap = p.obs - obs
            if gap <= 0:
                raise ValueError("Observation reorder failed")
            dist2 = ((lat7 - old_lat) * .0111195)**2 + ((lon7 - old_lon) * .0111195 * np.cos(np.deg2rad(p.lat)))**2
            if trip == np.int64(p.trip) and route == p.route and gap <= 120 and dist2 <= (30 * gap)**2:
                prev_time, prev_sid, track = obs, sid, previous_track
        if track < 0:
            track = counter[0]
            counter[0] += 1
        sid = platform(p, grid[0], grid[1], grid[2], grid[3], grid[4], radius_m)
        if sid >= 0 and sid != prev_sid:
            # For a discontinuity, the first in-radius fix has no approach bracket.
            events[n, 0], events[n, 1], events[n, 2] = p.route, sid, track
            events[n, 3], events[n, 4], events[n, 5] = max(prev_time, 0), p.obs, p.minute
            n += 1
        states[p.bus] = (np.int64(p.obs), np.int64(p.trip), np.int64(p.route), np.int64(lat7),
                         np.int64(lon7), np.int64(sid), np.int64(track))
    return events[:n]


def build_day(path, day, grid, output, member):
    native = reader()
    now = midnight(day)
    pending = np.empty(0, dtype=FIX)
    states = Dict.empty(types.uint64, types.UniTuple(types.int64, 7))
    counter = np.zeros(1, dtype=np.int64)
    chunks = []
    total = 0
    fresh = 0
    def advance(add, watermark):
        nonlocal pending
        all_rows = np.concatenate((pending, add))
        ready = all_rows['obs'] < watermark
        pending = all_rows[~ready]
        rows = all_rows[ready]
        if len(rows):
            order = np.lexsort((rows['bus'], rows['obs']))
            found = identify(rows[order], grid, states, counter)
            if len(found):
                chunks.append(found.copy())
    with open_db(path) as db:
        last_row = db.execute("SELECT max(rowid)+1 FROM vehicle_feed").fetchone()[0]
        start = 1
        for hour in range(24):
            end = boundary(db, f'{hour+1:02}:00:00') if hour < 23 else last_row
            for lo in range(start, end, 125000):
                hi = min(lo + 125000, end)
                raw, _, fixes = native(path, lo, hi, now, hour, hi - lo)
                if int(raw.sum()) != hi - lo:
                    raise ValueError("Incomplete GPS batch")
                total += hi - lo
                fresh += len(fixes)
                if len(fixes):
                    advance(fixes, int(fixes[-1]['recv']) - 90)
            start = end
    advance(np.empty(0, dtype=FIX), 2**31 - 1)
    census = read_census(day)
    if total != census['census']['raw_records'] or member['crc32'] != census['archive_member']['crc32']:
        raise ValueError("Source disagrees with October census")
    hits = np.concatenate(chunks) if chunks else np.empty((0, 6), dtype=np.int32)
    target = output / (day + '.npz')
    with target.with_suffix('.npz.pending').open('wb') as f:
        np.savez_compressed(f, **{name: hits[:, i] for i, name in enumerate(('route','stop','track','lower','upper','minute'))})
    target.with_suffix('.npz.pending').replace(target)
    print(day, total, 'source rows;', fresh, 'fresh identified positions;', len(hits), 'platform entries', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days', nargs='+', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--existing', type=Path, default=ROOT/'.near-miss-peak-20261121')
    p.add_argument('--archive', type=Path, default=ARCHIVE)
    p.add_argument('--seven', type=Path, default=Path('C:/Program Files/7-Zip/7z.exe'))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.scratch.mkdir(parents=True, exist_ok=True)
    members = archive_members(args.seven, args.archive)
    schedule = cache_schedule(ROOT/'delhi_buses_static_gtfs_v1.zip', ROOT/'data')
    grid = platform_grid(schedule)
    for day in args.days:
        if (args.output/(day + '.npz')).is_file():
            continue
        t = perf_counter()
        print('Extracting or reusing', day, flush=True)
        with daily_database(args.seven, args.archive, members[day], args.existing, args.scratch) as (db, source):
            print('Indexing', day, source, flush=True)
            build_day(db, day, grid, args.output, members[day])
        print('Finished', day, 'in', round(perf_counter() - t, 1), 'seconds', flush=True)


if __name__ == '__main__':
    main()
