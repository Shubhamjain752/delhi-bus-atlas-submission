"""Forecast when a passenger can board using previously witnessed platform passages."""
from bisect import bisect_left
from dataclasses import replace
from datetime import date, timedelta
import hashlib
import json
import logging
from math import ceil
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from .preferences import EXTRA_WALK_SECONDS
from .platform_comparison import Replay, pick, retain
from .joint import Line, choose
from .changes import total_walk, walks
from .common_lines import choose_lines, first_bus_forecast, prefer_supported, pickup_outlook


WINDOW = 90 * 60
NO_BUS = 10 ** 7
SOURCE = "gps_passage_history"
MIXED = "mixed_boarding_evidence"
LOG = logging.getLogger(__name__)


class BoardingHistory:
    def __init__(self, archive):
        meta = json.loads(str(archive["metadata"]))
        self.gtfs_sha256 = meta["gtfs_sha256"]
        self.start, self.split, self.end = (date.fromisoformat(meta[k]) for k in ("start", "split", "end"))
        if not self.start < self.split < self.end:
            raise ValueError("Invalid training periods in boarding history")
        keys = archive["keys"]
        self.index = {int(key): i for i, key in enumerate(keys)}
        self.offsets = np.asarray(archive["offsets"])
        if meta["version"] == 1:
            self.minutes = archive["minutes"]
        elif meta["version"] == 2 and meta.get("minute_encoding") == "delta16":
            self.minutes = archive["minute_deltas"]
            if self.minutes.ndim != 1 or self.minutes.dtype != np.dtype("<u2"):
                raise ValueError("Invalid boarding minute representation")
            # Unsigned addition wraps at 65536 when the next platform's minute
            # sequence restarts. Reuse the unpacked array during cold start.
            np.cumsum(self.minutes, dtype="<u2", out=self.minutes)
            if hashlib.sha256(self.minutes).hexdigest() != meta.get("minutes_sha256"):
                raise ValueError("Boarding minute checksum mismatch")
        else:
            raise ValueError("Unsupported boarding history format")
        if (self.minutes.ndim != 1 or self.minutes.dtype != np.dtype("<u2")
                or self.offsets.ndim != 1 or self.offsets.dtype.kind not in "iu"
                or len(keys) != len(self.index) or len(self.offsets) != len(keys) + 1
                or self.offsets[0] != 0 or self.offsets[-1] != len(self.minutes)
                or np.any(self.offsets[1:] <= self.offsets[:-1])):
            raise ValueError("Invalid boarding route/platform index")

    @classmethod
    def load(cls, directory, cache_path):
        path = Path(directory) / "boarding-history.npz"
        if path.is_file():
            try:
                with np.load(path, allow_pickle=False) as archive:
                    history = cls(archive)
            except (ValueError, TypeError, KeyError, IndexError, OSError, BadZipFile, EOFError) as exc:
                LOG.warning("Ignoring unusable boarding history %s: %s",path,exc)
                return None
            if Path(cache_path).stem.endswith(history.gtfs_sha256):
                return history
        return None

    def dates(self, target, issue):
        available = min(target, issue)
        if available < self.split:
            return (), 0
        end = self.end if available >= self.end else self.split
        limit = (end - self.start).days
        dates = [i for i in range(limit) if ((self.start + timedelta(days=i)).weekday() < 5) == (target.weekday() < 5)]
        return np.asarray(dates, dtype="i4"), limit

    def passages(self, routes, stop, days, ready, limit, operating=None, window=WINDOW):
        """First witnessed minute after reaching the platform on each historical day."""
        first = np.full(len(days), NO_BUS, dtype="i4")
        # Each minute bucket is represented by its midpoint. A bucket already past
        # that midpoint cannot qualify, even if only a few seconds have elapsed.
        try:
            platform = int(stop)
        except (TypeError, ValueError):
            return first
        for route in routes:
            try:
                index = self.index.get((int(route) << 32) + platform)
            except (TypeError, ValueError):
                continue
            if index is None:
                continue
            pool = self.minutes[self.offsets[index]:self.offsets[index + 1]]
            for lo, hi in operating[route] if operating is not None else [(-86400, NO_BUS)]:
                earliest = np.maximum(ready, lo)
                minute = days * 1440 + (earliest + 29) // 60
                pos = pool.searchsorted(minute)
                valid = pos < len(pool)
                found = pool[np.minimum(pos, len(pool) - 1)].astype("i4")
                departure = (found - days * 1440) * 60 + 30
                valid &= (found < limit * 1440) & (departure >= earliest) & (departure <= hi)
                valid &= departure <= ready + window
                np.minimum(first, departure, where=valid, out=first)
        return first


class BoardingForecast:
    def __init__(self, query, history):
        self.q, self.history = query, history
        self.days, self.cut = history.dates(query.depart.date(), query.asof.date())
        self.details = {}
        self.group_cache = {}
        self.partial = {}
        self.pickup_cache = {}
        self.passage_cache = {}
        self.operating = {}
        self.comparisons = {}
        self.preferred_platform = None
        self.regular_alternative = None
        self.wait_alternative = None
        self.pool_cache = {}
        self.wait_cache = {}
        self.platforms = None
        self.branches = {}
        self.preferred_pickup = None
        self.preferred_connection = None
        self.shorter_wait = None
        self.restricted = set()
        for day, trip in (*query.exclusions, *query.instances):
            entry = getattr(query.eta, "ids", {}).get(trip)
            if entry is not None:
                self.restricted.add(query.r.patterns[entry[0]].route)
        self.protected_runs = {(day, pid, index) for (day, pid), runs in query.position_runs.items()
                               for index in runs}
        issue = int(query.asof.timestamp())
        active_days = {day for _, day, _ in query.days}
        for key, proof in getattr(query.eta, "confirmed_starts", {}).items():
            day, pid, _ = key
            if (day in active_days and proof.next_received <= issue <= proof.expires
                    and (proof.disputed_at is None or proof.disputed_at > issue)):
                self.protected_runs.add(key)

    def protected(self, ride, i, j):
        pattern = self.q.r.patterns[ride.pid]
        if (ride.live_run_id or ride.position_anchor or ride.forecast_calls or ride.skipped
                or pattern.route in self.restricted
                or any(source in {"live", "live_inferred"} for source in ride.board_source[i:j+1])):
            return True
        return bool(self.protected_runs and
                    (ride.service_date, ride.pid, pattern.trips.index(ride.trip)) in self.protected_runs)

    def pickup_offset(self, label):
        """Prioritise a second transfer search by typical pickup at the origin platform."""
        _, pid, access, ride, i, _ = label
        pattern = self.q.r.patterns[pid]
        ready = self.q.start + access["seconds"]
        if self.protected(ride, i, i):
            # Only a boarding fix/forecast can justify an evidence-led search.
            return 0 if ride.position_anchor or ride.board_source[i] == "live" else None
        key = pattern.route, pattern.stops[i], ready
        if key not in self.pickup_cache:
            times = self.history.passages([pattern.route], pattern.stops[i], self.days, ready, self.cut)
            found = times[times < NO_BUS]
            self.pickup_cache[key] = (int(np.median(found)) if len(found) >= max(3, ceil(len(self.days)/2))
                                      else None)
        typical = self.pickup_cache[key]
        return None if typical is None else typical - ride.departures[i]

    def group(self, ride, i, j, *, other_lines=False):
        """Every active variant must serve the directed pair. Price the ride separately."""
        q = self.q
        pattern = q.r.patterns[ride.pid]
        key = ride.pid, ride.trip, ride.service_date, i, j
        if key in self.group_cache:
            base, alternatives = self.group_cache[key]
            return alternatives if other_lines else base
        board, path = pattern.stops[i], pattern.stops[i:j+1]
        supported, operating, templates, unsafe = {}, {}, {}, set(self.restricted)
        serving = {}
        for other_pid, a in q.r.at[board]:
            other = q.r.patterns[other_pid]
            try:
                b = other.stops.index(path[-1], a+1)
            except ValueError:
                b = None
            same = (not other.pickups[a] and b is not None and board not in other.stops[a+1:b+1]
                    and not other.drops[b])
            for offset, day, active in q.days:
                if other.service not in active:
                    continue
                # Include a tolerance for early or late vehicles when checking
                # branches. A short-turning line must never be offered in error.
                shift = offset + other.departures[a]
                start = bisect_left(other.starts, q.start - shift - 1800)
                # GPS history includes arrivals at terminal and drop-only stops.
                # The line label alone cannot distinguish these from a through run.
                end = bisect_left(other.starts, q.horizon - offset - other.arrivals[a] + 1801)
                if end > start:
                    if not same:
                        unsafe.add(other.route)
                    else:
                        serving.setdefault(other.route, set()).add((other_pid, a, b))
                        supported[other.route] = supported.get(other.route, 0) + end - start
                        intervals = operating.setdefault(other.route, [])
                        for departure in other.starts[start:end]:
                            intervals.append((shift + departure - 1800, shift + departure + 1800))
                        k = min(range(start,end), key=lambda k: abs(shift+other.starts[k]-ride.departures[i]))
                        diff = abs(shift+other.starts[k]-ride.departures[i])
                        if other.route not in templates or diff < templates[other.route][0]:
                            templates[other.route] = diff, other_pid, k, day, offset, a, b
        self.partial[board, path[-1]] = {r: serving[r] for r in serving
                                        if r in unsafe and r not in self.restricted}
        routes = sorted((r for r in supported if r not in unsafe), key=lambda r:(r != pattern.route, -supported[r], r))
        windows = {}
        for route in routes:
            intervals = []
            for lo, hi in sorted(operating[route]):
                if intervals and lo <= intervals[-1][1]:
                    intervals[-1] = intervals[-1][0], max(hi, intervals[-1][1])
                else:
                    intervals.append((lo,hi))
            windows[route] = intervals
        models = {pattern.route:(ride,i,j)}
        for rid in routes:
            if rid == pattern.route:
                continue
            _, pid, k, day, offset, a, b = templates[rid]
            ref = q.timeline(pid,k,day,offset,boarding_index=a)
            if ref and not self.protected(ref, a, b):
                models[rid] = ref,a,b
        safe = [r for r in routes if r in models]
        for rid in safe:
            self.operating[board, rid] = windows[rid]
        alternatives = safe, windows, models
        base = alternatives if pattern.route in safe else ([], {}, {})
        self.group_cache[key] = base, alternatives
        return alternatives if other_lines else base

    def rank(self, ranked, *, joint=False):
        if not len(self.days) or not ranked:
            return ranked
        # A partial journey with no mapped final walk cannot compare exits.
        self.platforms = {} if joint else None
        # The timetable search already bounds transfer enumeration. A delay
        # applied to an early choice can make any retained later choice viable.
        results = [self.estimate(entry) for entry in ranked]
        replaced = any(result is not entry for result, entry in zip(results, ranked))
        for entry in ranked:
            ride, i, j = entry[1][1][0]
            if self.protected(ride,i,j) or self.group(ride,i,j)[0] or not self.group(ride,i,j,other_lines=True)[0]:
                continue
            # A short-turning line can still have a specific through trip.
            # Keep that trip, and price a separate set containing only lines all
            # of whose active variants can pick up here and serve this exit.
            original_note = self.details.get(id(entry[1]))
            alternative = self.estimate(entry, other_first_lines=True)
            # An unsuccessful trial can record a fallback against its input.
            # Preserve the evidence of the specific scheduled choice we kept.
            if original_note is None:
                self.details.pop(id(entry[1]), None)
            else:
                self.details[id(entry[1])] = original_note
            if alternative is not None and alternative is not entry:
                details = self.details.get(id(alternative[1]))
                if details and details[1] and details[1][0]:
                    results.append(alternative)
                    replaced = True
        if self.platforms:
            for entry in self.platform_choices():
                results.append(entry)
                replaced = True
        self.platforms = None
        if not replaced:
            return ranked
        ordered = sorted((result for result in results if result is not None),
                         key=lambda entry: (entry[0], id(entry[1]) not in self.branches))
        # A line group is one passenger instruction even when several scheduled
        # lines originally led to it. Exact boarding and exit platforms matter.
        unique, seen = [], set()
        for entry in ordered:
            item = entry[1]
            info = self.details.get(id(item))
            if info and info[0]["source"] in (SOURCE, MIXED):
                key = tuple((self.q.r.patterns[r.pid].stops[i], self.q.r.patterns[r.pid].stops[j],
                             frozenset(leg["routes"]) if leg else (r.pid, r.trip, r.departures[i]))
                            for (r,i,j),leg in zip(item[1],info[1]))
                if id(item) in self.branches:
                    key += (("multiple exits",),)
                if key in seen:
                    continue
                seen.add(key)
            unique.append(entry)
        return unique

    def collect_platform(self, access, transfer, prefix, ready, board, walk, routes, models, times):
        """Pool final buses only when the passenger reaches exactly the same platform.

        Every preceding ride, walk and day-by-day readiness must agree.
        Only the final bus can use a different exit.
        """
        feeder = tuple((tuple((rid, refs[rid][0].pid, *refs[rid][1:]) for rid in names),
                        departures.tobytes(), choices.tobytes(), link["seconds"])
                       for (names, departures, choices, refs), link in zip(prefix, walks(transfer), strict=True))
        key = board, access["seconds"], feeder, ready.tobytes()
        pool = self.platforms.setdefault(key, {})
        for rid in routes:
            ride, i, j = models[rid]
            stop = self.q.r.patterns[ride.pid].stops[j]
            tail = ride.arrivals[j] - ride.departures[i] + walk["seconds"]
            candidate = Line(rid, stop, tail, walk["seconds"], times[rid],
                             (access, transfer, prefix, walk, models[rid]))
            old = pool.get((rid, stop))
            if old is None or candidate.tail < old.tail:
                pool[rid, stop] = candidate

    def platform_choices(self):
        for pool in self.platforms.values():
            if len({line.route for line in pool.values()}) < 2:
                continue
            policy = choose(pool.values(), self.q.horizon)
            if policy is None:
                continue
            valid = np.flatnonzero(policy.winner >= 0)
            ordered = valid[np.argsort(policy.finish[valid], kind="stable")]
            by_exit = {}
            for day in ordered:
                stop = policy.lines[policy.winner[day]].stop
                by_exit.setdefault(stop, []).append(day)
            # A passenger can only follow a line number if it leads to one
            # unambiguous exit, including when two operators share the label.
            exits = {}
            for line in policy.lines:
                exits.setdefault(self.q.r.routes[line.route][0], set()).add(line.stop)
            if any(len(stops) > 1 for stops in exits.values()):
                continue
            if len(policy.lines) < 2:
                continue
            middle = ordered[(len(ordered)-1)//2]
            main_stop = policy.lines[policy.winner[middle]].stop
            alternatives = []
            for stop, days in by_exit.items():
                typical = middle if stop == main_stop else days[(len(days)-1)//2]
                line = policy.lines[policy.winner[typical]]
                access, transfer, prefix, walk, _ = line.template
                refs = {r.route: r.template[-1] for r in policy.lines if r.stop == stop}
                rides, details = [], []
                for names, departures, choices, models in prefix:
                    ride, info = self.historical_leg(names, models, names[int(choices[typical])],
                                                     int(departures[typical]), len(valid))
                    rides.append(ride)
                    details.append(info)
                ride, info = self.historical_leg(list(refs), refs, line.route,
                                                 int(line.times[typical]), len(days))
                rides.append(ride)
                details.append(info)
                item = access, rides, transfer, walk
                finish = int(policy.finish[typical])
                sample = ordered if stop == main_stop else days
                evidence = dict(source=SOURCE, witnessed_days=len(sample), eligible_days=len(self.days),
                                typical_arrival=self.q.stamp(finish), cautious_arrival=None)
                if len(sample) >= ceil(.8*len(self.days)):
                    k = ceil(.8*len(sample))-1
                    slow = int(policy.finish[sample[k]])
                    pickups = sorted(int(prefix[0][1][d] if prefix else policy.lines[policy.winner[d]].times[d])
                                     - self.q.start - access["seconds"] for d in sample)
                    evidence.update(cautious_arrival=self.q.stamp(slow),
                                    typical_wait_seconds=pickups[(len(sample)-1)//2],
                                    cautious_wait_seconds=pickups[k], arrival_spread_seconds=slow-finish)
                self.details[id(item)] = evidence, details
                if stop == main_stop:
                    walking = access["seconds"] + walk["seconds"] + total_walk(transfer)
                    primary = ((finish, walking), item)
                else:
                    alternatives.append(item)
            if alternatives:
                self.branches[id(primary[1])] = alternatives
            yield primary

    def line_passages(self, route, stop, ready, windows, window=WINDOW):
        """Reuse identical lookups within this query, including day-specific transfer times."""
        times = np.asarray(ready, dtype="i4")
        key = route, stop, times.tobytes(), tuple(windows[route]), window
        if key not in self.passage_cache:
            if len(self.passage_cache) >= 16384:
                self.passage_cache.clear()
            self.passage_cache[key] = self.history.passages(
                [route], stop, self.days, times, self.cut, windows, window)
        return self.passage_cache[key]

    def useful_lines(self, routes, windows, models, stop, ready):
        if len(routes) < 2:
            return routes
        durations = {rid: ref.arrivals[b] - ref.departures[a]
                     for rid in routes for ref, a, b in (models[rid],)}
        ready = np.broadcast_to(np.asarray(ready, dtype="i4"), (len(self.days),))
        key = stop, ready.tobytes(), tuple((r, durations[r], tuple(windows[r])) for r in routes)
        if key not in self.pool_cache:
            # Days on which an earlier leg failed carry no information about
            # the wait at a connection. They still count against the full trip.
            valid = ready < self.q.horizon
            if not valid.any():
                return routes
            waits = {r: (self.line_passages(r, stop, ready, windows) - ready)[valid]
                     for r in routes}
            useful = choose_lines(durations, waits)
            self.pool_cache[key] = [r for r in routes if r in useful]
        return self.pool_cache[key]

    def estimate(self, entry, *, other_first_lines=False):
        q = self.q
        cost, item = entry
        access, rides, transfer, exit_walk = item
        if any(self.protected(r, i, j) for r, i, j in rides):
            return self.by_leg(entry, 0, other_first_lines) if len(rides) > 1 else entry
        ready = np.full(len(self.days), q.start + access["seconds"], dtype="i4")
        available = np.ones(len(self.days), dtype=bool)
        simulations = []
        for n, (ride, i, j) in enumerate(rides):
            p = q.r.patterns[ride.pid]
            if n:
                ready = ready + walks(transfer)[n-1]["seconds"] + q.buffer
            routes, windows, models = self.group(ride, i, j, other_lines=(n == 0 and other_first_lines))
            routes = self.useful_lines(routes, windows, models, p.stops[i], ready)
            first = np.full(len(self.days),NO_BUS,dtype="i4")
            choice = np.zeros(len(self.days),dtype="i4")
            line_times = {}
            def service_passes(window):
                for ri, rid in enumerate(routes):
                    times = self.line_passages(rid, p.stops[i], ready, windows, window)
                    line_times[rid] = times
                    take = times < first
                    first[take], choice[take] = times[take], ri
            service_passes(WINDOW)
            if n == 0 and np.count_nonzero(first < NO_BUS) < max(3,ceil(len(self.days)/2)):
                service_passes(180*60)
            if self.platforms is not None and n == len(rides)-1 and routes:
                self.collect_platform(access, transfer, tuple(simulations), ready, p.stops[i],
                                      exit_walk, routes, models, line_times)
            durations = [ref.arrivals[b]-ref.departures[a] for ref,a,b in (models[r] for r in routes)]
            dep = first
            available &= dep < NO_BUS
            simulations.append((routes,dep,choice,models))
            ready = dep + (np.asarray(durations,dtype="i4")[choice] if routes else 0)
        arrival = ready + exit_walk["seconds"]
        valid = np.flatnonzero(available & (arrival <= q.horizon))
        count, eligible = len(valid), len(self.days)
        if count < max(3, ceil(eligible / 2)):
            if len(rides) > 1:
                return self.by_leg(entry, count, other_first_lines)
            self.details[id(item)] = ({"source":"timetable_fallback", "status":"insufficient_history",
                                       "witnessed_days":count, "eligible_days":eligible}, [])
            return entry
        # Use the same historical day for every boarding and the final arrival.
        ordered = valid[np.argsort(arrival[valid], kind="stable")]
        typical = int(ordered[(count - 1) // 2])
        cautious = int(arrival[ordered[ceil(.8*count)-1]]) if count >= ceil(.8*eligible) else None
        changed, details = [], []
        for routes, departures, choices, models in simulations:
            leg, detail = self.historical_leg(routes, models, routes[int(choices[typical])],
                                              int(departures[typical]), count)
            changed.append(leg)
            details.append(detail)
        result = access, changed, transfer, exit_walk
        when = int(arrival[typical])
        evidence = {"source":SOURCE, "witnessed_days":count, "eligible_days":eligible,
                    "typical_arrival":q.stamp(when),
                    "cautious_arrival":q.stamp(cautious) if cautious is not None else None}
        if cautious is not None:
            # Use the same complete days for the two distributions. The slow
            # pickup and the slow finish can occur on different days.
            pickups = np.sort(simulations[0][1][valid])
            ready_at_stop = q.start + access["seconds"]
            evidence["typical_wait_seconds"] = int(pickups[(count-1)//2]) - ready_at_stop
            evidence["cautious_wait_seconds"] = int(pickups[ceil(.8*count)-1]) - ready_at_stop
            evidence["arrival_spread_seconds"] = cautious - when
        self.details[id(result)] = (evidence, details)
        return ((when, cost[1]), result)

    def historical_leg(self, routes, models, selected, departure, count):
        ride, i, j = models[selected]
        shift = departure - ride.departures[i]
        sources = list(ride.board_source)
        sources[i] = SOURCE
        adjusted = replace(ride, arrivals=[t+shift for t in ride.arrivals],
                           departures=[t+shift for t in ride.departures], board_source=sources)
        pattern = self.q.r.patterns[ride.pid]
        offset = (ride.service_date - self.q.depart.date()).days * 86400
        scheduled = offset + pattern.starts[pattern.trips.index(ride.trip)] + pattern.departures[i]
        lines = {r: {"ride_seconds": ref.arrivals[b]-ref.departures[a], "stop_count": b-a,
                     "stop_ids": self.q.r.patterns[ref.pid].stops[a:b+1]} for r, (ref,a,b) in models.items()
                 if r in routes}
        return (adjusted, i, j), {"routes": [selected]+[r for r in routes if r != selected],
                                 "trip_details": lines, "sample_days": count,
                                 "scheduled_reference_departure": self.q.stamp(scheduled)}

    def by_leg(self, entry, witnessed_chain, other_first_lines=False):
        """Use platform evidence independently, then recheck the actual connection."""
        cost, item = entry
        access, rides, transfer, exit_walk = item
        ready = self.q.start + access["seconds"]
        legs, details = [], []
        minimum = max(3, ceil(len(self.days) / 2))
        for index, (ride, i, j) in enumerate(rides):
            if index:
                ready += walks(transfer)[index-1]["seconds"] + self.q.buffer
                if any(details):
                    candidates = self.q.next_rides(ride.pid, i, ready)
                    ride = min((r for r in candidates if r.serves(j)), key=lambda r: r.arrivals[j], default=None)
                    if ride is None:
                        return None
            leg, detail = (ride, i, j), None
            if not self.protected(ride, i, j):
                routes, windows, models = self.group(ride, i, j, other_lines=(index == 0 and other_first_lines))
                if routes:
                    stop = self.q.r.patterns[ride.pid].stops[i]
                    routes = self.useful_lines(routes, windows, models, stop, ready)
                    times = np.stack([self.line_passages(r, stop, ready, windows)
                                      for r in routes])
                    first = times.min(axis=0)
                    found = np.flatnonzero((first < NO_BUS) & (first <= self.q.horizon))
                    if len(found) >= minimum:
                        day = found[np.argsort(first[found], kind="stable")[(len(found)-1)//2]]
                        selected = routes[int(times[:,day].argmin())]
                        leg, detail = self.historical_leg(routes, models, selected, int(first[day]), len(found))
            legs.append(leg)
            details.append(detail)
            ready = leg[0].arrivals[leg[2]]
        if not any(details):
            if not any(self.protected(r, i, j) for r, i, j in rides):
                self.details[id(item)] = ({"source":"timetable_fallback", "status":"insufficient_history",
                                           "witnessed_days":witnessed_chain, "eligible_days":len(self.days)}, [])
            return entry
        when = ready + exit_walk["seconds"]
        if when > self.q.horizon:
            return None
        result = access, legs, transfer, exit_walk
        self.details[id(result)] = ({"source":MIXED, "eligible_days":len(self.days),
                                     "witnessed_days":witnessed_chain}, details)
        return (when, cost[1]), result

    def comparison_stages(self, item):
        """Use exactly the advertised lines, including their individual last walks."""
        _, rides, transfer, _ = item
        info = self.details.get(id(item))
        if not info or info[0]["source"] != SOURCE:
            return None
        stages = []
        for n, (ride, i, _) in enumerate(rides):
            board = self.q.r.patterns[ride.pid].stops[i]
            final = n == len(rides)-1
            lines = []
            for branch in [item, *(self.branches.get(id(item), []) if final else [])]:
                model = self.details[id(branch)][1][n]
                for rid in model["routes"]:
                    lines.append((rid, self.operating[board, rid], model["trip_details"][rid]["ride_seconds"],
                                  branch[3]["seconds"] if final else 0))
            stages.append((walks(transfer)[n-1]["seconds"] if n else 0, (board, lines)))
        return stages

    def compare_platforms(self, selected, options):
        """Consider all retained paths, including stops absent from the visible cards."""
        if not selected or not len(self.days) or self.q.preference != "balanced":
            return selected
        baseline = selected[0][1]
        if any(self.protected(*leg) for leg in baseline[1]):
            return selected
        replay = Replay(self.history, self.days, self.cut, self.q)
        candidates, costs = [], []
        for entry in options:
            (_, walking), item = entry
            stages = self.comparison_stages(item)
            if not stages:
                continue
            score = replay.evaluate(item[0]["seconds"], stages)
            if score:
                self.comparisons[id(item)] = score
                candidates.append(entry)
                costs.append((score["median_seconds"], walking))
        if not candidates:
            return selected
        if id(baseline) not in self.comparisons:
            # A sparse record does not prove cancellation. Compare against
            # missing one departure of the advertised service, only when
            # another scheduled run is known. Leave the original selectable.
            ride, board, exit_index = baseline[1][0]
            later = self.q.next_rides(ride.pid, board, ride.departures[board]+1)
            gap = min((r.departures[board]-ride.departures[board] for r in later
                       if r.serves(exit_index)), default=0)
            budget = selected[0][0][0] - self.q.start + gap
            viable = [i for i, (seconds, _) in enumerate(costs) if seconds <= budget]
            if not viable:
                return selected
            candidates = [candidates[i] for i in viable]
            costs = [costs[i] for i in viable]
        winner = candidates[pick(costs)]
        if winner[1] is baseline:
            return selected
        self.preferred_platform = winner[1]
        self.preferred_pickup = self.preferred_connection = self.shorter_wait = None
        return retain(winner, options[0], selected, self.q.limit)

    def prefer_regular(self, selected, options, render):
        """Stress test a weak short wait without treating a tracker gap as a cancellation."""
        if not selected or not self.comparisons:
            return selected
        (finish, _), item = selected[0]
        if any(self.protected(*leg) for leg in item[1]):
            return selected

        def context(path):
            bus = next(leg for leg in render(path)["legs"] if leg["mode"] == "bus")
            return bus.get("pickup_history")

        evidence = context(item)
        if not evidence or 2 * evidence["days"] >= evidence["eligible_days"]:
            return selected
        ride, i, _ = item[1][0]
        forecast_wait = ride.departures[i] - self.q.start - item[0]["seconds"]
        extra = evidence["window_seconds"] - forecast_wait
        if extra <= 0:
            return selected
        # What if the rider has to wait the full observation window? The
        # alternative must fit both in the displayed plan and across past days.
        budget = finish - self.q.start + extra
        contenders = []
        for entry in options:
            (arrival, walk), path = entry
            score = self.comparisons.get(id(path))
            if path is item or not score or max(arrival-self.q.start, score["median_seconds"]) > budget:
                continue
            contenders.append((entry, (score["median_seconds"], walk)))
        while contenders:
            candidate, _ = contenders.pop(pick([cost for _, cost in contenders]))
            other = context(candidate[1])
            if other and 2 * other["days"] >= other["eligible_days"]:
                self.regular_alternative = candidate[1]
                self.preferred_platform = self.preferred_pickup = self.preferred_connection = self.shorter_wait = None
                return retain(candidate, options[0], selected, self.q.limit)
        return selected

    def outlook(self, board, routes, ready):
        key = board, ready, tuple(sorted(routes))
        if key not in self.wait_cache:
            self.wait_cache[key] = pickup_outlook(
                self.history, self.days, self.cut, board, key[-1], ready)
        return self.wait_cache[key]

    def compare_first_services(self, selected, options):
        """Consider missed pickups even when a later leg lacks enough history for a full replay."""
        if not selected or len(self.days) < 3 or self.q.preference != "balanced":
            return selected
        first = selected[0][1]
        if any(self.protected(*leg) for leg in first[1]):
            return selected
        def price(entry):
            (finish, walking), item = entry
            ride, i, j = item[1][0]
            pattern = self.q.r.patterns[ride.pid]
            board = pattern.stops[i]
            ready = self.q.start + item[0]["seconds"]
            info = self.details.get(id(item))
            model = info and info[1] and info[1][0]
            routes = set(model["routes"] if model else [pattern.route])
            if not model:
                leg = {"route_id": pattern.route}
                deadline = None
                if len(item[1]) > 1:
                    onward, a, _ = item[1][1]
                    deadline = onward.departures[a] - walks(item[2])[0]["seconds"] - self.q.buffer
                self.add_other_lines(leg, ride, i, j, ready, deadline)
                routes.update(r["route_id"] for r in leg.get("boarding_routes", []))
            for branch in self.branches.get(id(item), []):
                routes.update(self.details[id(branch)][1][0]["routes"])
            return finish-self.q.start, ride.departures[i]-ready, walking, self.outlook(board, routes, ready)

        pool = [selected[0]]
        scores = [price(selected[0])]
        total, wait, _, evidence = scores[0]
        if not evidence or evidence["first_hour_wait_s"] <= wait:
            return selected
        budget = total - wait + evidence["first_hour_wait_s"]
        for entry in options:
            (arrival, _), item = entry
            if item is first or 10*(arrival-self.q.start) > 9*budget:
                continue
            if any(self.protected(*leg) for leg in item[1]):
                continue
            # Do not reward a promising first leg that regularly misses the change.
            comparison = self.comparisons.get(id(item))
            if comparison and 10*comparison["median_seconds"] > 9*budget:
                continue
            score = price(entry)
            if not score[3]:
                continue
            pool.append(entry)
            scores.append(score)
        choice = prefer_supported(scores)
        if not choice:
            return selected
        self.wait_alternative = pool[choice][1]
        return retain(pool[choice], options[0], selected, self.q.limit)

    def destination_checks(self, plan, item):
        """Offer a branch only when a specific through run fits the rest of the trip.

        A route number alone cannot identify that run. Keep these choices
        outside the unconditional line set and its historical wait estimate.
        """
        access, rides, transfer, _ = item
        ride, i, j = rides[0]
        if not len(self.days) or self.protected(ride, i, j):
            return
        self.group(ride, i, j)
        pattern = self.q.r.patterns[ride.pid]
        board, exit_stop = pattern.stops[i], pattern.stops[j]
        variants = self.partial.get((board, exit_stop), {})
        if not variants:
            return
        bus = next(l for l in plan["legs"] if l["mode"] == "bus")
        if pattern.route in variants:
            bus["confirm_exit_stop"] = True
        ready = self.q.start + access["seconds"]
        # A direct alternative is useful if it can still beat waiting another
        # half hour. A transfer has a firm deadline at the onward platform.
        latest = min(self.q.horizon - item[3]["seconds"], ride.arrivals[j] + 1800)
        if len(rides) > 1:
            onward, index, _ = rides[1]
            latest = onward.departures[index] - walks(transfer)[0]["seconds"] - self.q.buffer
        alternatives = []
        for route, patterns in variants.items():
            if route == pattern.route:
                continue
            choices = []
            for pid, a, b in sorted(patterns):
                for run in self.q.next_rides(pid, a, ready):
                    if (not run.serves(b) or run.departures[a] < ready or run.arrivals[b] > latest
                            or self.protected(run, a, b)):
                        continue
                    choices.append((run.arrivals[b], run.departures[a], pid))
            if choices:
                arrival, depart, pid = min(choices)
                terminal = self.q.r.patterns[pid].stops[-1]
                alternatives.append(dict(route_id=route, route=self.q.r.routes[route][0],
                                         exit_stop_id=exit_stop, towards=self.q.r.stops[terminal]["name"],
                                         example_departure=self.q.stamp(depart), ride_seconds=arrival-depart,
                                         board_by_for_connection=(self.q.stamp(latest-(arrival-depart))
                                                                  if len(rides)>1 else None)))
        if alternatives:
            bus["check_destination_routes"] = sorted(
                alternatives, key=lambda x: (x["example_departure"], x["route_id"]))

    def pickup_context(self, stop, routes, ready):
        """Count dates with a line sighting, regardless of the eventual exit.

        A tracker gap cannot identify a cancelled bus. This descriptive count
        explains weak evidence and never changes a forecast or a live status.
        """
        window = 30 * 60
        seen = self.history.passages(routes, stop, self.days, ready, self.cut, window=window)
        return dict(days=int(np.count_nonzero(seen < NO_BUS)), eligible_days=len(self.days),
                    window_seconds=window)

    def decorate(self, plan, item):
        if id(item) in self.comparisons:
            plan["platform_comparison"] = self.comparisons[id(item)]
        if item is getattr(self, "wait_alternative", None):
            plan["recommendation_reason"] = "historical_pickup_risk"
        elif item is self.regular_alternative:
            plan["recommendation_reason"] = "more_frequent_sightings"
        elif item is self.preferred_platform:
            plan["recommendation_reason"] = "historical_journey_comparison"
        elif item is self.shorter_wait:
            plan["recommendation_reason"] = "shorter_historical_wait"
        elif item is self.preferred_pickup:
            plan["recommendation_reason"] = "better_supported_pickup"
        elif item is self.preferred_connection:
            plan["recommendation_reason"] = "earlier_with_history"
        info = self.details.get(id(item))
        models = []
        if info is not None:
            reliability, models = info
            plan["reliability"] = reliability
        access, rides, transfer, _ = item
        ready = self.q.start + access["seconds"]
        bus_legs = [l for l in plan["legs"] if l["mode"] == "bus"]
        for index, (leg, (ride, i, j)) in enumerate(zip(bus_legs, rides)):
            allowance = (walks(transfer)[index]["seconds"] + self.q.buffer
                         if index + 1 < len(rides) else 0)
            model = models[index] if index < len(models) else None
            if model is None:
                if len(self.days):
                    allowed = None
                    if index + 1 < len(rides):
                        onward, board, _ = rides[index+1]
                        allowed = onward.departures[board] - allowance
                    self.add_other_lines(leg, ride, i, j, ready, allowed)
                ready = ride.arrivals[j] + allowance
                continue
            leg.pop("origin_departure", None)
            leg.pop("boarding_position", None)
            leg["boarding_routes"] = [{"route_id":rid,"route":self.q.r.routes[rid][0],
                                       **model["trip_details"][rid]} for rid in model["routes"]]
            leg["boarding_estimate"] = {"source":SOURCE, "sample_days":model["sample_days"],
                                        "eligible_days":reliability["eligible_days"],
                                        "scheduled_reference_departure":model["scheduled_reference_departure"],
                                        "ride_time_basis":"specific_line_in_historical_scenario"}
            ready = ride.arrivals[j] + allowance

        if len(self.days) and rides and not self.protected(*rides[0]):
            first = bus_legs[0]
            routes = {first["route_id"]}
            routes.update(line["route_id"] for line in first.get("boarding_routes", []))
            if len(rides) == 1:
                for branch in self.branches.get(id(item), []):
                    routes.update(self.details[id(branch)][1][0]["routes"])
            first["pickup_history"] = self.pickup_context(
                first["from"]["id"], sorted(routes), self.q.start + access["seconds"])
            ready_at_stop = self.q.start + access["seconds"]
            outlook = self.outlook(first["from"]["id"], routes, ready_at_stop)
            if outlook:
                typical = outlook["median_wait_s"]
                first["pickup_outlook"] = dict(outlook, median_at=(
                    self.q.stamp(ready_at_stop + typical) if typical is not None else None))
            forecast = first_bus_forecast(self.history, self.days, self.cut, first["from"]["id"],
                                          sorted(routes), ready_at_stop)
            if forecast:
                typical = forecast["wait_seconds"]
                forecast["at"] = self.q.stamp(ready_at_stop + typical)
                first["first_bus_forecast"] = forecast
                if len(rides) > 1:
                    ride, i, j = rides[0]
                    onward, a, _ = rides[1]
                    latest = (onward.departures[a] - walks(transfer)[0]["seconds"] - self.q.buffer
                              - (ride.arrivals[j] - ride.departures[i]))
                    forecast["connection_at_risk"] = ready_at_stop + typical > latest
                    if outlook and outlook["median_wait_s"] is not None:
                        first["pickup_outlook"]["connection_at_risk"] = ready_at_stop + outlook["median_wait_s"] > latest

    def add_other_lines(self, leg, ride, i, j, ready, latest_arrival):
        """A forecast for one vehicle does not remove other usable lines at its platform."""
        routes, windows, refs = self.group(ride, i, j)
        stop = self.q.r.patterns[ride.pid].stops[i]
        if windows:
            routes = self.useful_lines(routes, windows, refs, stop, ready)
        if routes and leg["route_id"] not in routes:
            routes = [leg["route_id"], *routes]
            refs = {**refs, leg["route_id"]: (ride, i, j)}
        if len(routes) < 2:
            return
        choices = []
        for rid in routes:
            ref, a, b = refs[rid]
            if rid == leg["route_id"]:
                candidate = ride
            else:
                candidates = self.q.next_rides(ref.pid, a, ready)
                candidate = next((r for r in candidates if r.serves(b)
                                  and r.departures[a] <= ready + WINDOW
                                  and (latest_arrival is None or r.arrivals[b] <= latest_arrival)), None)
            if candidate is None:
                continue
            duration = candidate.arrivals[b] - candidate.departures[a]
            choice = {"route_id":rid, "route":self.q.r.routes[rid][0], "ride_seconds":duration,
                      "stop_count":b-a, "stop_ids":self.q.r.patterns[candidate.pid].stops[a:b+1]}
            if latest_arrival is not None:
                choice["board_by_for_connection"] = self.q.stamp(latest_arrival - duration)
            choices.append(choice)
        if len(choices) > 1:
            leg["boarding_routes"] = choices

    def other_exits(self, plan, ranked):
        """Find additional direct lines a passenger can use without changing platforms."""
        buses = [leg for leg in plan["legs"] if leg["mode"] == "bus"]
        if len(buses) != 1:
            return []
        first = buses[0]
        known = {first["route_id"], *(line["route_id"] for line in first.get("boarding_routes", []))}
        exits = {first["to"]["id"]}
        walk_limit = plan["egress_walk_seconds"] + EXTRA_WALK_SECONDS
        remaining_limit = plan["ride_seconds"] + walk_limit
        candidates = []
        for cost, item in ranked:
            _, rides, _, walk = item
            if id(item) in self.branches:
                continue
            if len(rides) != 1 or walk["seconds"] > walk_limit:
                continue
            ride, board, exit_index = rides[0]
            stops = self.q.r.patterns[ride.pid].stops
            if stops[board] != first["from"]["id"] or stops[exit_index] in exits:
                continue
            info = self.details.get(id(item))
            if not info or info[0]["source"] != SOURCE:
                continue
            model = info[1][0]
            lines = [route for route in model["routes"] if route not in known and
                     model["trip_details"][route]["ride_seconds"] + walk["seconds"] <= remaining_limit]
            if lines:
                candidates.append((cost, stops[exit_index], item, lines))

        choices = []
        while candidates and len(choices) < 2:
            # Cover as many new lines as possible. Break ties by predicted finish.
            best = min(candidates, key=lambda c: (-sum(r not in known for r in c[3]), c[0]))
            _, stop, item, lines = best
            extra = [route for route in lines if route not in known]
            if not extra:
                break
            choices.append((item, extra))
            known.update(extra)
            candidates = [candidate for candidate in candidates if candidate[1] != stop]
        return choices

    def prefer_shorter_wait(self, selected, options, baseline):
        """Break close decisions using observed waits without changing the ETA."""
        (finish, walk), first = selected[0]

        def wait_cost(item, evidence):
            ride, board, _ = item[1][0]
            displayed = ride.departures[board] - self.q.start - item[0]["seconds"]
            return displayed + evidence["cautious_wait_seconds"]

        def score(cost, waiting, evidence):
            # Keep the forecast intact. Give equal weight to the displayed wait,
            # the slower-day wait and the spread in arrival times.
            arrival, walking = cost
            return 3 * (arrival + walking) + waiting + evidence["arrival_spread_seconds"]

        best = selected[0]
        first_wait = wait_cost(first, baseline)
        best_score = score(best[0], first_wait, baseline)
        for cost, item in options:
            if 10 * (cost[0] - finish) >= finish - self.q.start:
                break
            if len(item[1]) > len(first[1]):
                continue
            evidence = self.details.get(id(item), ({}, []))[0]
            if "cautious_wait_seconds" not in evidence:
                continue
            if evidence["witnessed_days"] < baseline["witnessed_days"]:
                continue
            waiting = wait_cost(item, evidence)
            if waiting >= first_wait:
                continue
            candidate_score = score(cost, waiting, evidence)
            if candidate_score < best_score:
                best, best_score = (cost, item), candidate_score
        if best is selected[0] or self.q.limit < 2:
            return selected
        # The held-out replay found that promoting this choice to first
        # worsened pickup forecasts. Offer it alongside the original instead.
        rest = [entry for entry in selected[1:] if entry[1] is not best[1]]
        if len(rest) + 2 > self.q.limit:
            fastest = min(selected + [best], key=lambda entry: entry[0])
            removable = next((entry for entry in reversed(rest) if entry is not fastest), None)
            if removable is None:
                return selected
            rest.remove(removable)
        self.shorter_wait = best[1]
        return [selected[0], best, *rest]

    def prefer_evidence(self, selected, options):
        if not selected or self.q.preference != "balanced":
            return selected
        first_cost, first = selected[0]
        source = self.details.get(id(first))
        if source and "cautious_wait_seconds" in source[0]:
            return self.prefer_shorter_wait(selected, options, source[0])
        # A well-observed first pickup can still lead to a timetable-only
        # connection. Compare complete arrivals before accepting that change.
        if (source and source[0]["source"] == MIXED and source[1][0] and not all(source[1][1:])
                and not any(self.protected(*leg) for leg in first[1])):
            for candidate in options:
                (arrival, walk), item = candidate
                if arrival >= first_cost[0]:
                    break
                if len(item[1]) > len(first[1]):
                    continue
                info = self.details.get(id(item))
                if not info or info[0]["source"] != SOURCE:
                    continue
                if 5 * info[0]["witnessed_days"] >= 4 * info[0]["eligible_days"]:
                    self.preferred_connection = item
                    return [candidate] + [entry for entry in selected if entry[1] is not item][:self.q.limit-1]
        if not source or (source[0]["source"] == SOURCE or (source[1] and source[1][0])):
            return selected
        slack = (first_cost[0] - self.q.start) // 10
        first_ride, a, b = first[1][0]
        if first_ride.position_anchor or first_ride.board_source[a] == "live":
            return selected
        substitute_slack = None
        credible = []
        for cost, item in options:
            info = self.details.get(id(item))
            ride, board, _ = item[1][0]
            anchored = ride.position_anchor or ride.board_source[board] == "live"
            supported = info and (info[0]["source"] == SOURCE or (info[0]["source"] == MIXED and info[1][0]))
            # Weigh extra walking against the trip time and pickup evidence.
            # Do not discard a platform at an arbitrary extra minute of walking.
            regular_direct = (len(first[1]) > 1 and len(item[1]) == 1 and info
                              and info[0]["source"] == SOURCE
                              and info[0].get("eligible_days", 0) > 0
                              and 5 * info[0].get("witnessed_days", 0) >= 4 * info[0]["eligible_days"])
            if not (anchored or supported) or len(item[1]) > len(first[1]):
                continue
            allowance = slack
            if (cost[0] > first_cost[0]+slack and cost[1] == first_cost[1] and info and info[1]
                    and info[1][0] and self.same_platforms(first, item)):
                # At identical stops, compare a regular line group with the
                # risk of waiting for the next through run of the named bus.
                if substitute_slack is None:
                    subsequent = self.q.next_rides(first_ride.pid, a, first_ride.departures[a]+1)
                    gaps = [r.departures[a]-first_ride.departures[a] for r in subsequent if r.serves(b)]
                    substitute_slack = min(900, min(gaps)//2) if gaps else 900
                ambiguous = not self.group(first_ride,a,b)[0] and self.group(first_ride,a,b,other_lines=True)[0]
                # If the label also covers short turns, a second timetable
                # entry gives no assurance of another through bus. Prefer the
                # co-located group when GPS saw the complete chain on four of
                # five comparable days. Keep the earlier specific run listed.
                regular = info[0]["source"] == SOURCE and info[0]["witnessed_days"] * 5 >= info[0]["eligible_days"] * 4
                allowance = max(slack, 900 if ambiguous and regular else substitute_slack)
            extra_walk = max(0, cost[1]-first_cost[1])
            penalty = 0 if anchored or regular_direct else extra_walk
            if cost[0] + penalty <= first_cost[0]+allowance:
                credible.append((cost,item))
        if not credible:
            return selected
        best = min(credible,key=lambda e:(e[0][0]+e[0][1],e[0][0]))
        self.preferred_pickup = best[1]
        return [best]+[entry for entry in selected if entry[1] is not best[1]][:self.q.limit-1]

    def same_platforms(self, first, other):
        def platforms(item):
            return [(self.q.r.patterns[r.pid].stops[i], self.q.r.patterns[r.pid].stops[j]) for r,i,j in item[1]]
        return platforms(first) == platforms(other)
