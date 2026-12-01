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


WINDOW = 90 * 60
NO_BUS = 10 ** 7
SOURCE = "gps_passage_history"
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
        self.restricted = set()
        for day, trip in (*query.exclusions, *query.instances):
            entry = getattr(query.eta, "ids", {}).get(trip)
            if entry is not None:
                self.restricted.add(query.r.patterns[entry[0]].route)
        for day, pid in query.position_runs:
            self.restricted.add(query.r.patterns[pid].route)
        issue = int(query.asof.timestamp())
        active_days = {day for _, day, _ in query.days}
        for (day, pid, _), proof in getattr(query.eta, "confirmed_starts", {}).items():
            if (day in active_days and proof.next_received <= issue <= proof.expires
                    and (proof.disputed_at is None or proof.disputed_at > issue)):
                self.restricted.add(query.r.patterns[pid].route)

    def group(self, ride, i, j):
        """Each active variant must serve the same directed pair with comparable riding time."""
        q = self.q
        pattern = q.r.patterns[ride.pid]
        key = ride.pid, ride.trip, ride.service_date, i, j
        if key in self.group_cache:
            return self.group_cache[key]
        board, path = pattern.stops[i], pattern.stops[i:j+1]
        duration = pattern.arrivals[j] - pattern.departures[i]
        supported, operating, templates, unsafe = {}, {}, {}, set(self.restricted)
        for other_pid, a in q.r.at[board]:
            other = q.r.patterns[other_pid]
            try:
                b = other.stops.index(path[-1], a+1)
            except ValueError:
                b = None
            same = (not other.pickups[a] and b is not None and board not in other.stops[a+1:b+1] and not other.drops[b]
                    and abs(other.arrivals[b] - other.departures[a] - duration) <= min(300, max(120,duration//5)))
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
                        supported[other.route] = supported.get(other.route, 0) + end - start
                        intervals = operating.setdefault(other.route, [])
                        for departure in other.starts[start:end]:
                            intervals.append((shift + departure - 1800, shift + departure + 1800))
                        k = min(range(start,end), key=lambda k: abs(shift+other.starts[k]-ride.departures[i]))
                        diff = abs(shift+other.starts[k]-ride.departures[i])
                        if other.route not in templates or diff < templates[other.route][0]:
                            templates[other.route] = diff, other_pid, k, day, offset, a, b
        routes = []
        if pattern.route in supported and pattern.route not in unsafe:
            routes = [pattern.route] + sorted((r for r in supported if r not in unsafe and r != pattern.route),
                                              key=lambda r: (-supported[r], r))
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
        for rid in routes[1:]:
            _, pid, k, day, offset, a, b = templates[rid]
            ref = q.timeline(pid,k,day,offset,boarding_index=a)
            if (ref and not ref.skipped and not ref.live_run_id and not ref.position_anchor
                    and not any(s.startswith("live") for s in ref.board_source[a:b+1])):
                models[rid] = ref,a,b
        safe = [r for r in routes if r in models]
        self.group_cache[key] = safe, windows, models
        return safe, windows, models

    def rank(self, ranked):
        if not len(self.days) or not ranked:
            return ranked
        # The timetable search already bounds transfer enumeration. A delay
        # applied to an early choice can make any retained later choice viable.
        results = [self.estimate(entry) for entry in ranked]
        if not any(result[1] is not entry[1] for result, entry in zip(results, ranked)):
            return ranked
        ordered = sorted(results, key=lambda entry: entry[0])
        # A line group is one passenger instruction even when several scheduled
        # lines originally led to it. Exact boarding and exit platforms matter.
        unique, seen = [], set()
        for entry in ordered:
            item = entry[1]
            info = self.details.get(id(item))
            if info and info[0]["source"] == SOURCE:
                key = tuple((self.q.r.patterns[r.pid].stops[i], self.q.r.patterns[r.pid].stops[j],
                             frozenset(leg["routes"])) for (r,i,j),leg in zip(item[1],info[1]))
                if key in seen:
                    continue
                seen.add(key)
            unique.append(entry)
        return unique

    def estimate(self, entry):
        q = self.q
        cost, item = entry
        access, rides, transfer, exit_walk = item
        # Preserve specific vehicle/trip forecasts and operational restrictions.
        if any(r.live_run_id or r.position_anchor or r.forecast_calls or r.skipped
               or any(s.startswith("live") for s in r.board_source[i:j+1])
               or q.r.patterns[r.pid].route in self.restricted for r,i,j in rides):
            return entry
        ready = np.full(len(self.days), q.start + access["seconds"], dtype="i4")
        available = np.ones(len(self.days), dtype=bool)
        simulations = []
        for n, (ride, i, j) in enumerate(rides):
            p = q.r.patterns[ride.pid]
            if n:
                ready = ready + transfer["seconds"] + q.buffer
            routes, windows, models = self.group(ride, i, j)
            first = np.full(len(self.days),NO_BUS,dtype="i4")
            choice = np.zeros(len(self.days),dtype="i4")
            def service_passes(window):
                for ri, rid in enumerate(routes):
                    times = self.history.passages([rid],p.stops[i],self.days,ready,self.cut,windows,window)
                    take = times < first
                    first[take], choice[take] = times[take], ri
            service_passes(WINDOW)
            if n == 0 and np.count_nonzero(first < NO_BUS) < max(3,ceil(len(self.days)/2)):
                service_passes(180*60)
            durations = [ref.arrivals[b]-ref.departures[a] for ref,a,b in (models[r] for r in routes)]
            dep = first
            available &= dep < NO_BUS
            simulations.append((routes,dep,choice,models))
            ready = dep + (np.asarray(durations,dtype="i4")[choice] if routes else 0)
        arrival = ready + exit_walk["seconds"]
        valid = np.flatnonzero(available & (arrival <= q.horizon))
        count, eligible = len(valid), len(self.days)
        if count < max(3, ceil(eligible / 2)):
            self.details[id(item)] = ({"source":"timetable_fallback", "status":"insufficient_history",
                                       "witnessed_days":count, "eligible_days":eligible}, [])
            return entry
        # Select one complete historical scenario so that its walks, two
        # boardings and arrival agree. Both legs use the same historical day.
        ordered = valid[np.argsort(arrival[valid], kind="stable")]
        typical = int(ordered[(count - 1) // 2])
        cautious = int(arrival[ordered[ceil(.8*count)-1]]) if count >= ceil(.8*eligible) else None
        changed, details = [], []
        for routes, departures, choices, models in simulations:
            selected_route = routes[int(choices[typical])]
            ride,i,j = models[selected_route]
            shift = int(departures[typical]) - ride.departures[i]
            sources = list(ride.board_source)
            sources[i] = SOURCE
            adjusted = replace(ride, arrivals=[t+shift for t in ride.arrivals],
                               departures=[t+shift for t in ride.departures], board_source=sources)
            changed.append((adjusted,i,j))
            pattern = q.r.patterns[ride.pid]
            day_offset = (ride.service_date - q.depart.date()).days * 86400
            scheduled = day_offset + pattern.starts[pattern.trips.index(ride.trip)] + pattern.departures[i]
            ordered_routes = [selected_route]+[r for r in routes if r!=selected_route]
            rides_by_route = {r:{"ride_seconds":ref.arrivals[b]-ref.departures[a],"stop_count":b-a,
                                 "stop_ids":q.r.patterns[ref.pid].stops[a:b+1]}
                             for r,(ref,a,b) in models.items() if r in routes}
            details.append({"routes":ordered_routes, "trip_details":rides_by_route,
                            "scheduled_reference_departure":q.stamp(scheduled)})
        result = access, changed, transfer, exit_walk
        when = int(arrival[typical])
        self.details[id(result)] = ({"source":SOURCE, "witnessed_days":count, "eligible_days":eligible,
                                     "typical_arrival":q.stamp(when),
                                     "cautious_arrival":q.stamp(cautious) if cautious is not None else None}, details)
        return ((when, cost[1]), result)

    def decorate(self, plan, item):
        info = self.details.get(id(item))
        if info is None:
            return
        reliability, models = info
        plan["reliability"] = reliability
        for leg, model in zip((l for l in plan["legs"] if l["mode"] == "bus"), models):
            leg.pop("origin_departure", None)
            leg.pop("boarding_position", None)
            leg["boarding_routes"] = [{"route_id":rid,"route":self.q.r.routes[rid][0],
                                       **model["trip_details"][rid]} for rid in model["routes"]]
            leg["boarding_estimate"] = {"source":SOURCE, "sample_days":reliability["witnessed_days"],
                                        "eligible_days":reliability["eligible_days"],
                                        "scheduled_reference_departure":model["scheduled_reference_departure"],
                                        "ride_time_basis":"specific_line_in_historical_scenario"}

    def prefer_evidence(self, selected, options):
        if not selected or self.q.preference != "balanced":
            return selected
        first_cost, first = selected[0]
        source = self.details.get(id(first))
        if not source or source[0]["source"] != "timetable_fallback":
            return selected
        slack = (first_cost[0] - self.q.start) // 10
        credible = []
        for cost, item in options:
            info = self.details.get(id(item))
            if (info and info[0]["source"] == SOURCE and len(item[1]) <= len(first[1])
                    and cost[0] <= first_cost[0]+slack and cost[1] <= first_cost[1]+120):
                credible.append((cost,item))
        if not credible:
            return selected
        best = min(credible,key=lambda e:(e[0][0]+e[0][1],e[0][0]))
        return [best]+[entry for entry in selected if entry[1] is not best[1]][:self.q.limit-1]
