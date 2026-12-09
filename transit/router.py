"""Earliest-arrival search on fixed bus patterns and a routable pedestrian graph."""

import json
import math
import re
import sqlite3
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from functools import cached_property, lru_cache
from heapq import merge
from inspect import signature
from pathlib import Path

from .schedule import cache_schedule, rows
from .preferences import balanced_selection, show_alternatives
from .changes import extend, total_walk, walks
from . import connections, transfer_index, transfer_risk
from .boarding import PlatformPath
from .boarding_history import BoardingHistory, BoardingForecast


IST = timezone(timedelta(hours=5, minutes=30))
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ALL_STOPS_SERVED = frozenset()
BOARDING_UNCERTAINTY_SECONDS = 60
MINIMUM_ALERT_GAIN_SECONDS = 300
NEAREST_TRANSFER_PLATFORMS = 12
TRANSFER_CANDIDATES_PER_PASS = 180
NEARBY_PLATFORM_SCREEN_M = 800
NEARBY_ALIGHTING_RADIUS_M = 400
DEPARTURE_BOARD_SECONDS = 30 * 60
POSITION_BOARD_STOPS = 8
POSITION_BOARD_SECONDS = 20 * 60
# The map rounds pins to five decimal places (under one metre in Delhi).
PLATFORM_PIN_RADIUS_M = 1


def normalized(text):
    return " ".join(re.findall(r"[\w]+", str(text).casefold()))


def approximate_m(a, b):
    dy = (a[0] - b[0]) * 111195
    dx = (a[1] - b[1]) * 111195 * math.cos(math.radians((a[0] + b[0]) / 2))
    return math.hypot(dx, dy)


def coords(stop):
    return stop["lat"], stop["lon"]


def local(dt):
    return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)


@dataclass
class Pattern:
    route: str
    service: str
    shape: str
    stops: list
    arrivals: list
    departures: list
    pickups: list
    drops: list
    sequences: list
    starts: list
    trips: list


@dataclass
class Ride:
    pid: int
    trip: str
    arrivals: list
    departures: list
    sources: list
    board_source: list
    skipped: frozenset
    service_date: date
    live_run_id: str | None = None
    forecast_calls: frozenset | None = None
    position_anchor: tuple | None = None

    def serves(self, index):
        return index not in self.skipped and (self.forecast_calls is None or index in self.forecast_calls)


class Router:
    def __init__(self, gtfs_path, data_dir, walking, eta):
        self.gtfs_path = gtfs_path
        self.cache_path = cache_schedule(gtfs_path, data_dir)
        self.boarding_history = BoardingHistory.load(data_dir, self.cache_path)
        self.walking, self.eta = walking, eta
        self.change_links = {}
        self.patterns, self.at = [], defaultdict(list)
        with closing(sqlite3.connect(self.cache_path)) as db:
            meta = {k: json.loads(v) for k,v in db.execute("SELECT * FROM metadata")}
            self.stops = {i: {"id": i, "name": n, "lat": lat, "lon": lon} for i,n,lat,lon in meta["stops"]}
            self.routes = {i: (n,a) for i,n,a in meta["routes"]}
            for route, service, shape, *fields in db.execute("SELECT * FROM patterns"):
                stops, arrivals, departures, pickups, drops, sequences, trips = map(json.loads, fields)
                if not all(s in self.stops for s in stops):
                    continue
                starts, ids = zip(*trips)
                p = Pattern(route,service,shape,stops,arrivals,departures,pickups,drops,sequences,starts,ids)
                for k, s in enumerate(stops):
                    self.at[s].append((len(self.patterns), k))
                self.patterns.append(p)
        self.calendar = meta["calendar"]
        self.exceptions = {(r["date"],r["service_id"]): r["exception_type"] for r in meta["exceptions"]}
        self.feed_info = meta["feed"]
        self.stats = {"stops": len(self.stops), "routes": len(self.routes), "patterns": len(self.patterns),
                      "trips": sum(len(p.trips) for p in self.patterns), "feed_info": self.feed_info}
        self.names, self.exact, self.grid = {}, defaultdict(list), defaultdict(list)
        for s, val in self.stops.items():
            self.names[s] = normalized(val["name"])
            self.exact[self.names[s]].append(s)
            self.grid[self._cell(coords(val))].append(s)
        self.entrances, self.entrance_names = {}, {}
        entrance_file = Path(data_dir) / "metro-entrances.json"
        if entrance_file.is_file():
            for row in json.loads(entrance_file.read_text(encoding="utf-8")):
                entrance_id = f"osm:node:{row['osm_node']}"
                point = {key: row[key] for key in ("name", "street", "lat", "lon")}
                self.entrances[entrance_id] = {"id": None, "entrance_id": entrance_id, **point}
                for alias in (row["name"], *row["aliases"]):
                    self.entrance_names[normalized(alias)] = entrance_id
        self.max_service = max((p.starts[-1]+p.departures[-1] for p in self.patterns),default=0)
        self.transfer_index = transfer_index.load(self)

    @staticmethod
    def _cell(c):
        return (math.floor(c[0]*150), math.floor(c[1]*150))

    def _nearby(self, c, radius):
        y,x = self._cell(c)
        cells = max(1, math.ceil(radius / 500))
        result = []
        for dy in range(-cells,cells+1):
            for dx in range(-cells,cells+1):
                for s in self.grid.get((y+dy,x+dx), ()):
                    d = approximate_m(c, coords(self.stops[s]))
                    if d <= radius and s in self.at:
                        result.append((d,s))
        return sorted(result)

    def search(self, query, limit=10):
        q = normalized(query)
        if not q:
            return []
        tokens = q.split()
        candidates = [s for s,n in self.names.items() if s == str(query) or q in n
                      or all(token in n for token in tokens)]
        candidates.sort(key=lambda s:(s != str(query), self.names[s] != q, not self.names[s].startswith(q),
                                      len(self.names[s]), -len(self.at.get(s, ())), s))
        return [self.stops[s].copy() for s in candidates[:limit]]

    def _place(self, value):
        if isinstance(value, dict):
            if str(value.get("id")) in self.stops:
                return self.stops[str(value["id"])]
            if value.get("entrance_id") in self.entrances:
                return self.entrances[value["entrance_id"]]
            value = (value["lat"], value["lon"])
        if isinstance(value, str) and value in self.stops:
            return self.stops[value]
        point = value if isinstance(value,(list,tuple)) else str(value).split(",")
        if len(point) == 2:
            try:
                lat,lon = map(float,point)
            except (TypeError,ValueError):
                pass
            else:
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError("Coordinates are outside the valid latitude/longitude range.")
                return {"id": None, "name": f"{lat:.5f}, {lon:.5f}", "lat":lat,"lon":lon}
        if isinstance(value, str):
            if value in self.entrances:
                return self.entrances[value]
            name = normalized(value)
            if name not in self.exact and name in self.entrance_names:
                return self.entrances[self.entrance_names[name]]
        result = self.search(str(value),1)
        if not result:
            raise ValueError(f"Could not find a GTFS stop named '{value}'. Use a stop name, ID or latitude,longitude.")
        return result[0]

    @lru_cache(maxsize=60)
    def _active(self, day):
        d = day.strftime("%Y%m%d")
        active = {r["service_id"] for r in self.calendar
                  if r["start_date"] <= d <= r["end_date"] and r[WEEKDAYS[day.weekday()]] == "1"}
        for (date, service), operation in self.exceptions.items():
            if date == d:
                if operation == "1":
                    active.add(service)
                else:
                    active.discard(service)
        return active

    @lru_cache(maxsize=500)
    def _geometry(self, pid):
        p = self.patterns[pid]
        with closing(sqlite3.connect(self.cache_path)) as db:
            row = db.execute("SELECT points FROM shapes WHERE id=?", (p.shape,)).fetchone()
        fallback = [list(coords(self.stops[s])) for s in p.stops]
        if not row:
            return fallback, list(range(len(fallback))), "ordered_stops"
        points = json.loads(row[0])
        if len(points) < 2:
            return fallback, list(range(len(fallback))), "ordered_stops"
        indexes, start = [], 0
        for lat,lon in fallback:
            pos = min(range(start,len(points)),key=lambda k:
                      (points[k][0]-lat)**2 + 0.77*(points[k][1]-lon)**2)
            if approximate_m((lat,lon),points[pos]) > 350:
                return fallback, list(range(len(fallback))), "ordered_stops"
            indexes.append(pos)
            start = pos
        return points, indexes, "gtfs_shape"

    @lru_cache(maxsize=500)
    def shape_measures(self, pid):
        """Metres along the published shape at stops with a close alignment."""
        points, indexes, kind = self._geometry(pid)
        if kind != "gtfs_shape":
            return [None] * len(indexes)
        cumulative = [0.0]
        for first, second in zip(points, points[1:]):
            cumulative.append(cumulative[-1] + approximate_m(first, second))
        return [cumulative[k] if approximate_m(coords(self.stops[s]), points[k]) <= 75 else None
                for s, k in zip(self.patterns[pid].stops, indexes)]

    @lru_cache(maxsize=2048)
    def platform_path(self, pid, index):
        pattern = self.patterns[pid]
        if index+1 >= len(pattern.stops) or not pattern.shape:
            return None
        points, indexes, kind = self._geometry(pid)
        if kind != 'gtfs_shape' or approximate_m(points[indexes[index+1]],coords(self.stops[pattern.stops[index+1]])) > 75:
            return None
        return PlatformPath.build(points,indexes,index,coords(self.stops[pattern.stops[index]]))

    @cached_property
    def trip_directions(self):
        # Older portable indexes omit this optional GTFS column.
        with zipfile.ZipFile(self.gtfs_path) as feed:
            return {row["trip_id"]:int(row["direction_id"]) for row in rows(feed,"trips.txt")
                    if row.get("direction_id") in ("0","1")}

    def journeys(self, origin, destination, depart, **kwargs):
        query = _Query(self, local(depart), kwargs)
        try:
            return query.run(self._place(origin), self._place(destination))
        finally:
            # The forecast refers back to its query. Release the per-request
            # walking and timetable caches immediately, even on a failed search.
            query.boarding_forecast = None

    def between_nearby_stops(self, origin, destination, depart, **options):
        """A separate platform-to-platform example when either outside walk is unknown.

        The rider supplies their own access. The assumed ready time is never
        added as a walking estimate or scored as a complete trip.
        """
        limit = min(1100, options.get("max_walk_m", 1100))
        if limit > 0:
            result = self._stop_example(origin, destination, depart, min(800, limit), 15, options)
            if result or limit <= 800:
                return result
            return self._stop_example(origin, destination, depart, limit, 20, options)
        return None

    def _stop_example(self, origin, destination, depart, radius, minutes, options):
        ready = local(depart) + timedelta(minutes=minutes)
        opts = dict(options, limit=1, preference="earliest", allow_estimated_walks=False)
        opts.setdefault("asof", depart)
        opts["horizon_seconds"] = max(0, opts.get("horizon_seconds", 14400)-minutes*60)
        query = _Query(self, ready, opts)
        # Each platform is a possible start/end in its own right. Only
        # the intervening bus rides, waits and mapped transfers are returned.
        def platforms(place):
            return {s:dict(seconds=0, distance_m=0, geometry=[], source="platform_boundary")
                    for _,s in self._nearby(coords(place), radius)}
        starts, ends = platforms(origin), platforms(destination)
        if not starts or not ends or starts.keys() & ends.keys():
            return None
        plans = query.run(origin, destination, platforms=(starts, ends))["journeys"]
        if not plans:
            return None
        legs = plans[0]["legs"]
        bus = [i for i, leg in enumerate(legs) if leg["mode"] == "bus"]
        if not bus:
            return None
        steps = legs[bus[0]:bus[-1]+1]
        return dict(ready_at=ready.isoformat(), legs=steps,
                    origin_gap_m=round(approximate_m(coords(origin), coords(steps[0]["from"]))),
                    destination_gap_m=round(approximate_m(coords(destination), coords(steps[-1]["to"]))))


def alternative_exit(plan, journey, routes):
    """Latest boarding time that matches the first plan's predicted finish, per extra line."""
    finish = datetime.fromisoformat(plan["arrival"])
    walk = journey["egress_walk_seconds"]
    bus = next(leg for leg in journey["legs"] if leg["mode"] == "bus")
    cutoffs = {
        line["route_id"]: (finish - timedelta(seconds=walk + line["ride_seconds"])).isoformat()
        for line in bus["boarding_routes"] if line["route_id"] in routes
    }
    return {"additional_route_ids": routes, "journey": journey, "board_by_to_match_arrival": cutoffs}


class _Query:
    def __init__(self, router, depart, options):
        self.r, self.depart = router, depart
        self.asof = local(options.get("asof") or depart)
        self.midnight = depart.replace(hour=0,minute=0,second=0,microsecond=0)
        self.start = int((depart-self.midnight).total_seconds())
        self.horizon = self.start + int(options.get("horizon_seconds", 14400))
        self.limit = max(1, min(8,int(options.get("limit",3))))
        self.preference = options.get("preference","earliest")
        self.transfers = max(0,min(3,int(options.get("max_transfers",3))))
        self.allow_estimates = bool(options.get("allow_estimated_walks", True))
        self.buffer = max(0,int(options.get("transfer_buffer_seconds",90)))
        # Search both ends before applying the passenger's walking preference.
        self.max_walk = max(0,int(options.get("max_walk_m",1600)))
        self.transfer_walk = max(0,int(options.get("transfer_walk_m",transfer_index.RADIUS)))
        self.walk_cache, self.timelines, self.itineraries = {}, {}, {}
        self.platform_services = {}
        self.earlier_boardings = {}
        self.eta = options.get("eta", router.eta)
        exclusions=getattr(self.eta,"trip_exclusions",None)
        self.exclusions=exclusions(int(self.asof.timestamp())) if exclusions else {}
        lookup = getattr(self.eta,"vehicle_runs",None)
        self.instances = lookup(int(self.asof.timestamp())) if lookup else {}
        self._position_passages = None
        position_lookup = getattr(self.eta,"journey_positions",None)
        self.position_runs = (position_lookup(self.asof) if position_lookup
                              and options.get("use_position_board_times",True) else {})
        self.instance_boards = defaultdict(set)
        for (day,trip), runs in self.instances.items():
            self.exclusions.pop((day,trip),None)  # All restrictions are now applied per confirmed vehicle.
            pid,k = self.eta.ids[trip]
            for run in runs:
                for stop in run.times:
                    self.instance_boards[day,pid,stop].add(k)
        self.bounded_walk = bool(router.walking and "max_distance_m" in signature(router.walking.route).parameters)
        self.days = []
        forecast_days = set(getattr(self.eta,'forecast_service_dates',lambda asof: ())(int(self.asof.timestamp())))
        forecast_days.update(day for day,_ in self.position_runs)
        for offset in (-1,0,1):
            day = (self.midnight+timedelta(days=offset)).date()
            if offset == -1 and self.r.max_service < self.start + 86400 and day not in forecast_days:
                continue
            if offset == 1 and self.horizon < 86400 and day not in forecast_days:
                continue
            self.days.append((86400*offset, day, self.r._active(day)))
        history = getattr(router, "boarding_history", None)
        self.boarding_forecast = (BoardingForecast(self, history)
                                  if history and options.get("use_boarding_history", True) else None)

    def walk(self, a, b, limit=None):
        ca, cb = coords(a), coords(b)
        if (a["id"] is None) != (b["id"] is None) and approximate_m(ca, cb) <= PLATFORM_PIN_RADIUS_M:
            pin, platform = (a, b) if a["id"] is None else (b, a)
            if not pin.get("entrance_id"):
                pin_coords, platform_coords = coords(pin), coords(platform)
                if pin_coords == platform_coords or any(
                    (round(platform["lat"], digits), round(platform["lon"], digits)) == pin_coords
                    for digits in range(5, 16)
                ):
                    matches = self.r._nearby(pin_coords, PLATFORM_PIN_RADIUS_M)
                    if len(matches) == 1 and matches[0][1] == platform["id"]:
                        return {"seconds": 0, "distance_m": 0, "geometry": [list(platform_coords)], "source": "same_stop"}
                    if pin_coords == platform_coords:
                        # A pin shared by different platforms cannot identify a boarding side.
                        return None
        if ca == cb:
            if a["id"] and b["id"] and a["id"] != b["id"]:
                # Different boarding platforms with only a shared coordinate have no verified crossing.
                return None
            return {"seconds":0,"distance_m":0,"geometry":[list(ca)],"source":"same_stop"}
        if limit is None:
            limit = max(self.max_walk,self.transfer_walk)
        key = ca, cb, limit
        if key not in self.walk_cache:
            options = {"max_distance_m": limit} if self.bounded_walk else {}
            walk = self.r.walking.route(ca,cb,**options) if self.r.walking else None
            if not walk and self.allow_estimates:
                estimate = (getattr(self.r.walking, "planning_estimate", None)
                            or getattr(self.r.walking, "gap_estimate", None))
                if estimate:
                    walk = estimate(ca, cb, max_distance_m=limit)
            self.walk_cache[key] = walk
        return self.walk_cache[key]

    def endpoint(self, place, outgoing):
        # An explicit platform can always be used, even if it has no mapped footpath.
        # The map can round a platform pin even when the walking allowance is zero.
        radius = self.max_walk if place["id"] is not None or place.get("entrance_id") else max(self.max_walk, PLATFORM_PIN_RADIUS_M)
        nearby = self.r._nearby(coords(place), radius)
        if place["id"] in self.r.at:
            nearby = [(0,place["id"])] + [e for e in nearby if e[1] != place["id"]]
        result = {}
        for _,s in nearby:
            stop = self.r.stops[s]
            w = (self.walk(place, stop, limit=self.max_walk) if outgoing
                 else self.walk(stop, place, limit=self.max_walk))
            if w and w["distance_m"] <= self.max_walk:
                result[s] = w
        return result

    def timeline(self, pid, k, day, offset, instance=None, boarding_index=None, position=None):
        key = pid,k,offset,instance.live_run_id if instance else None,boarding_index,position
        if key in self.timelines:
            return self.timelines[key]
        p = self.r.patterns[pid]
        start = p.starts[k]
        if instance is None and (day,p.trips[k]) in self.instances:
            return None
        skipped=instance.skipped if instance else self.exclusions.get((day,p.trips[k]),ALL_STOPS_SERVED)
        if skipped is None:
            return None
        arrivals, departures, sources, board_sources = [], [], [], []
        origin_epoch = int(self.midnight.timestamp())+offset
        live_fn = getattr(self.eta,"departure",None)
        boarding_fn = getattr(self.eta,"boarding_departure",live_fn)
        now = int(self.asof.timestamp())
        forecast_calls = set() if instance else None
        last_live = None
        for i,stop in enumerate(p.stops):
            sch_arr,sch_dep = start+p.arrivals[i],start+p.departures[i]
            source = "schedule"
            if i:
                run = sch_arr-start-p.arrivals[i-1]
                if self.eta:
                    run, source = self.eta.duration(p.route,p.stops[i-1],stop,
                        arrivals[-1]-offset,run,asof=self.asof,service_date=day)
                # GPS stop passages bracket upstream dwell and road travel together.
                arrival = max(departures[-1],arrivals[-1]+max(0,round(run)))
            else:
                arrival = offset+sch_arr
            if position is not None and i == position[0]:
                arrival = position[1] - int(self.midnight.timestamp())
            departure = arrival if i in skipped else arrival+sch_dep-sch_arr
            if instance:
                live = instance.times.get(stop)
                if live is not None:
                    if live <= now + 5400 and (i == boarding_index or now-30 <= live):
                        forecast_calls.add(i)
                    else:
                        live = None
            else:
                lookup = boarding_fn if i == boarding_index else live_fn
                live = lookup(p.trips[k],stop,day,origin_epoch+sch_dep,now) if lookup else None
            if live is not None:
                # A vehicle can be far ahead of its timetable. Keep the live
                # clock fixed and reconcile only the inferred times preceding it.
                live_depart = int(live) - int(self.midnight.timestamp())
                live_arrive = live_depart - (sch_dep - sch_arr)
                if last_live is None:
                    shift = live_arrive - arrival
                    for n in range(i):
                        arrivals[n] += shift
                        departures[n] += shift
                        if shift:
                            board_sources[n] = "live_inferred"
                else:
                    fixed = departures[last_live]
                    live_depart = max(fixed, live_depart)
                    live_arrive = max(fixed, live_arrive)
                    if arrival > fixed:
                        scale = (live_arrive - fixed) / (arrival - fixed)
                        for n in range(last_live + 1, i):
                            arrivals[n] = fixed + round((arrivals[n] - fixed) * scale)
                            departures[n] = fixed + round((departures[n] - fixed) * scale)
                            board_sources[n] = "live_inferred"
                            sources[n] = "live_inferred"
                arrival, departure = live_arrive, live_depart
                last_live = i
                source = "live"
            arrivals.append(arrival)
            departures.append(departure)
            sources.append(source)
            board_sources.append("live" if live is not None else
                                 "upstream_gps" if position is not None and i > position[0] else
                                 "schedule" if not i else source)
        result = Ride(pid,p.trips[k],arrivals,departures,sources,board_sources,skipped,day,
                      instance.live_run_id if instance else None, frozenset(forecast_calls) if instance else None,
                      position)
        self.timelines[key] = result
        return result

    def trip_timelines(self, pid, k, day, offset, boarding_index=None):
        trip = self.r.patterns[pid].trips[k]
        for instance in self.instances.get((day,trip), (None,)):
            ride = self.timeline(pid,k,day,offset,instance,boarding_index)
            if ride is not None:
                yield ride

    def next_rides(self, pid, i, ready, *, before_walk_ready=None):
        p = self.r.patterns[pid]
        choices = []
        for offset,day,active in self.days:
            if p.service not in active:
                continue
            j = bisect_left(p.starts,ready-offset-p.departures[i])
            # A delayed prior departure or an early nominal departure can change a connection.
            prev = max(0,j-2,bisect_left(p.starts,ready-offset-p.departures[i]-3600))
            indexes = set()
            eligible = 0
            for k in range(prev,len(p.starts)):
                if p.starts[k]+offset+p.departures[i] > self.horizon+1800:
                    break
                skipped=self.exclusions.get((day,p.trips[k]),ALL_STOPS_SERVED)
                if skipped is None or i in skipped:
                    continue
                indexes.add(k)
                if k>=j and not skipped and (day,p.trips[k]) not in self.instances:
                    eligible+=1
                    if eligible==4:
                        break
            live_options=getattr(self.eta,"live_candidates",None)
            recent_calls = ()
            if live_options:
                midnight=int(self.midnight.timestamp())
                asof = int(self.asof.timestamp())
                recent_calls = live_options(pid,p.stops[i],day,0,midnight+ready-1,asof)
                indexes.update(live_options(pid,p.stops[i],day,midnight+ready,midnight+self.horizon,
                                            asof))
            indexes.update(self.instance_boards.get((day,pid,p.stops[i]), ()))
            position_runs = self.position_runs.get((day,pid),{})
            indexes.update(position_runs)
            for k in sorted(indexes):
                position = position_runs.get(k)
                if position is not None and i != position[0]:
                    # A fix at the boarding platform cannot by itself establish
                    # when the doors close. Retain the original forecast there.
                    if i < position[0]:
                        continue
                    if i-position[0] <= POSITION_BOARD_STOPS:
                        ride = self.timeline(pid,k,day,offset,position=position)
                        if ride is None:
                            continue
                        issue = int((self.asof-self.midnight).total_seconds())
                        if ride.departures[i] <= issue + POSITION_BOARD_SECONDS:
                            if ride.serves(i) and max(ready,issue) <= ride.departures[i] <= self.horizon:
                                choices.append(ride)
                            continue
                # A recent expired call still takes precedence over its nominal timetable departure.
                board_index = i if k in recent_calls else None
                for ride in self.trip_timelines(pid,k,day,offset,boarding_index=board_index):
                    if ride.serves(i) and ready <= ride.departures[i] <= self.horizon:
                        choices.append(ride)
        if before_walk_ready is not None:
            choices = [ride for ride in choices if ride.departures[i] < before_walk_ready
                       and not self.observed_downstream(ride.service_date,ride,i)]
        ordered=sorted(choices,key=lambda ride:ride.departures[i])
        if any(ride.live_run_id for ride in ordered):
            # One vehicle may overtake another, or only forecast part of the route.
            best = {}
            for ride in ordered:
                for j in range(i+1,len(p.stops)):
                    if not p.drops[j] and ride.serves(j) and (j not in best or ride.arrivals[j] < best[j].arrivals[j]):
                        best[j] = ride
            return [ride for ride in ordered if any(ride is winner for winner in best.values())
                    or ride is ordered[0]]
        if not ordered or not ordered[0].skipped:
            return ordered[:1]
        # A later departure can be the first bus that serves a skipped alighting point.
        selected=[ordered[0]]
        missing={j for j in ordered[0].skipped if j>i and not p.drops[j]}
        for ride in ordered[1:]:
            if not missing:
                break
            if missing-ride.skipped:
                selected.append(ride)
                missing.intersection_update(ride.skipped)
        return selected

    def save(self, access, rides, transfer, egress):
        arrival = rides[-1][0].arrivals[rides[-1][2]]+egress["seconds"]
        if arrival > self.horizon:
            return
        signature = tuple(self.r.patterns[ride.pid].route for ride,_,_ in rides)
        # The same line can have very different waits one stop apart. Only
        # merge equivalent platform pairs until we have priced the waits.
        if self.boarding_forecast and len(self.boarding_forecast.days):
            signature += tuple((self.r.patterns[r.pid].stops[i], self.r.patterns[r.pid].stops[j])
                               for r,i,j in rides)
        previous = self.itineraries.get(signature)
        walking = access["seconds"]+egress["seconds"]+total_walk(transfer)
        cost = arrival,walking
        if previous is None or cost < previous[0]:
            self.itineraries[signature] = cost,(access,rides,transfer,egress)

    def remaining_direct_links(self, access, egress):
        """Check direct stop pairs before pruning away either end for transfer search."""
        ends = defaultdict(list)
        for _, stop in self.r._nearby(coords(self.destination), self.max_walk):
            for pid, j in self.r.at[stop]:
                if not self.r.patterns[pid].drops[j]:
                    ends[pid].append((j, stop))

        unverified = []
        for distance, stop in self.r._nearby(coords(self.origin), self.max_walk):
            for pid, i in self.r.at[stop]:
                pattern = self.r.patterns[pid]
                if pattern.pickups[i]:
                    continue
                missing = [(j, end) for j, end in ends.get(pid, ())
                           if j > i and not (stop in access and end in egress)]
                if not missing:
                    continue
                approach = self.walk(self.origin, self.r.stops[stop])
                verified = approach is not None and approach["distance_m"] <= self.max_walk
                if not verified and distance > NEARBY_PLATFORM_SCREEN_M:
                    continue
                exits = []
                for j, end in missing:
                    walk = self.walk(self.r.stops[end], self.destination)
                    if walk is not None and walk["distance_m"] <= self.max_walk and (verified or not walk.get("estimated")):
                        exits.append((j, walk))
                if not exits:
                    continue
                if not verified:
                    unverified.append((distance, pid, i, exits))
                    continue
                ready = self.start + approach["seconds"]
                self.collect_earlier_boardings(pid, i, approach, exits)
                for ride in self.next_rides(pid, i, ready):
                    for j, walk in exits:
                        if ride.serves(j):
                            self.save(approach, [(ride, i, j)], None, walk)
        return unverified

    def collect_earlier_boardings(self, pid, i, approach, exits):
        """A departure visible from the platform that the mapped access walk misses."""
        walk_ready = self.start + approach["seconds"]
        earliest = max(self.start + 1, math.ceil((self.asof-self.midnight).total_seconds()))
        if earliest >= walk_ready or not exits:
            return
        pattern = self.r.patterns[pid]
        board = pattern.stops[i]
        for ride in self.next_rides(pid, i, earliest, before_walk_ready=walk_ready):
            departure = ride.departures[i]
            for j, walk in exits:
                finish = ride.arrivals[j] + walk["seconds"]
                if not ride.serves(j) or ride.arrivals[j] <= departure or finish > self.horizon:
                    continue
                # At each boarding pole show the next direct departure for each
                # line. Choose the best verified exit for that departure.
                key = board, self.r.routes[pattern.route][0]
                rank = departure, finish, walk["seconds"], pattern.route, ride.trip, j
                if key in self.earlier_boardings and self.earlier_boardings[key][0] <= rank:
                    continue
                self.earlier_boardings[key] = rank, {
                    **self.service_times(ride,i,j),
                    "boarding_stop":self.r.stops[board], "alighting_stop":self.r.stops[pattern.stops[j]],
                    "service_date":ride.service_date.isoformat(),
                    "access_walk_seconds":approach["seconds"], "access_walk_distance_m":approach["distance_m"],
                    "walk_ready_at":self.stamp(walk_ready), "seconds_before_walk_ready":walk_ready-departure,
                    "egress_walk_seconds":walk["seconds"],
                }

    def nearby_platform_options(self, unverified):
        """Display a stop departure separately when the approach on foot is unknown."""
        boards = defaultdict(dict)
        for distance, pid, i, exits in unverified:
            pattern = self.r.patterns[pid]
            # Geometric distance only screens out departures that are already too soon
            # at the usual walking pace. It supplies no passenger path or arrival time.
            earliest = self.start + max(1, math.ceil(distance / 1.25))
            for ride in self.next_rides(pid, i, earliest):
                if ride.departures[i] > self.start + DEPARTURE_BOARD_SECONDS:
                    continue
                for j, walk in exits:
                    if not ride.serves(j) or ride.arrivals[j] <= ride.departures[i]:
                        continue
                    finish = ride.arrivals[j] + walk["seconds"]
                    if finish > self.horizon:
                        continue
                    platform = pattern.stops[i]
                    board = boards[platform]
                    label = self.r.routes[pattern.route][0]
                    rank = (finish, ride.departures[i], distance, pattern.route)
                    if label in board and board[label][0] <= rank:
                        continue
                    board[label] = rank, {
                        **self.service_times(ride, i, j), "boarding_stop":self.r.stops[platform],
                        "alighting_stop":self.r.stops[pattern.stops[j]],
                        "straight_line_to_board_m":round(distance),
                        "egress_walk_seconds":walk["seconds"],
                        "destination_at":self.stamp(finish),
                    }
        services = (service for board in boards.values() for service in board.values())
        return [option for _, option in sorted(services, key=lambda item:item[0])]

    def service_times(self, ride, i, j):
        route = self.r.patterns[ride.pid].route
        return {"route_id":route, "route":self.r.routes[route][0], "trip_id":ride.trip,
                "departure_at":self.stamp(ride.departures[i]), "alight_at":self.stamp(ride.arrivals[j]),
                "departure_source":ride.board_source[i], **self.position_evidence(ride)}

    def position_evidence(self, ride):
        if ride.position_anchor is None:
            return {}
        index, observed, received = ride.position_anchor
        return {"boarding_position": {"observed_stop_id":self.r.patterns[ride.pid].stops[index],
                                      "observed_at":datetime.fromtimestamp(observed,IST).isoformat(),
                                      "received_at":datetime.fromtimestamp(received,IST).isoformat()}}

    def origin_evidence(self, ride):
        pattern = self.r.patterns[ride.pid]
        first = next((i for i, restriction in enumerate(pattern.pickups) if restriction == 0), None)
        if first is None:
            return {}
        trip_index = pattern.trips.index(ride.trip)
        second = pattern.starts[trip_index] + pattern.departures[first]
        scheduled = datetime.combine(ride.service_date, datetime.min.time(), IST) + timedelta(seconds=second)
        departure = {"origin": self.r.stops[pattern.stops[first]], "service_date": ride.service_date.isoformat(),
                     "scheduled_at": scheduled.isoformat(), "as_of": self.asof.isoformat(), "status": "unconfirmed"}
        lookup = getattr(self.eta, "origin_departure", None)
        if lookup:
            departure.update(lookup(ride, trip_index, first, self.asof))
        return {"origin_departure": departure}

    def same_platform_services(self, item):
        """Other lines a passenger can board here and leave at the same exit stop."""
        approach, [(chosen, first, last)], _, egress = item
        pattern = self.r.patterns[chosen.pid]
        board, exit_stop = pattern.stops[first], pattern.stops[last]
        ready = self.start + approach["seconds"]
        key = board, exit_stop, ready
        if key not in self.platform_services:
            exits = defaultdict(list)
            for pid, j in self.r.at[exit_stop]:
                if not self.r.patterns[pid].drops[j]:
                    exits[pid].append(j)
            by_line = {}
            for pid, i in self.r.at[board]:
                candidate = self.r.patterns[pid]
                downstream = [j for j in exits.get(pid, ()) if j > i]
                if candidate.pickups[i] or not downstream:
                    continue
                for ride in self.next_rides(pid, i, ready):
                    if ride.departures[i] > ready + DEPARTURE_BOARD_SECONDS:
                        continue
                    for j in downstream:
                        if not ride.serves(j) or ride.arrivals[j] <= ride.departures[i]:
                            continue
                        if ride.arrivals[j] + egress["seconds"] > self.horizon:
                            continue
                        rank = ride.departures[i], ride.arrivals[j], candidate.route
                        label = self.r.routes[candidate.route][0]
                        if label not in by_line or rank < by_line[label][0]:
                            by_line[label] = rank, self.service_times(ride, i, j)
            self.platform_services[key] = [s for _,s in sorted(by_line.values(), key=lambda x:x[0])]
        selected_line = self.r.routes[pattern.route][0]
        return [service for service in self.platform_services[key] if service["route"] != selected_line]

    @staticmethod
    def distinct_choices(ranked):
        """Keep a change onto a through bus only if it reduces the passenger's walk."""
        def final_call(rides):
            ride, _, j = rides[-1]
            # Trip IDs can recur on another day or on another live vehicle.
            return ride.pid, ride.trip, ride.live_run_id, j, ride.arrivals[j]
        through = {}
        for cost, (_, rides, _, _) in ranked:
            if len(rides) == 1:
                through.setdefault(final_call(rides), cost)
        distinct = []
        for cost, item in ranked:
            rides = item[1]
            direct_cost = through.get(final_call(rides))
            if len(rides) == 1 or direct_cost is None or direct_cost > cost:
                distinct.append((cost, item))
        return distinct

    def run(self, origin, destination, *, platforms=None):
        self.origin, self.destination = origin,destination
        self.other_starting_stops = []
        self.endpoint_stops_considered = 0
        self.max_transfer_candidates = TRANSFER_CANDIDATES_PER_PASS
        if coords(origin)==coords(destination) and (None in (origin["id"],destination["id"])
                                                     or origin["id"]==destination["id"]):
            dt=self.depart.isoformat()
            same={"mode":"walk","from":origin,"to":destination,"departure":dt,"arrival":dt,"seconds":0,
                  "geometry":[list(coords(origin))],"source":"same_location","distance_m":0}
            return self.result([{"departure":dt,"arrival":dt,"duration_seconds":0,"transfers":0,
                                 "walk_seconds":0,"access_walk_seconds":0,"transfer_walk_seconds":0,
                                 "egress_walk_seconds":0,"wait_seconds":0,"ride_seconds":0,"legs":[same]}],[])
        access, egress = platforms or (self.endpoint(origin,True), self.endpoint(destination,False))
        if platforms is None and self.max_walk:
            # Also show the allowance for a nearby stop even if none of its
            # services made the shortlist. Keep the original departure time.
            for distance, stop in self.r._nearby(coords(origin), min(800, self.max_walk)):
                approach = access.get(stop)
                if (approach and not approach.get("estimated")) or not any(
                    not self.r.patterns[pid].pickups[i] and i+1 < len(self.r.patterns[pid].stops)
                    for pid, i in self.r.at[stop]
                ):
                    continue
                hint = dict(stop=self.r.stops[stop], straight_line_m=round(distance))
                if approach:
                    hint.update(walk_seconds=approach["seconds"], distance_m=approach["distance_m"],
                                ready_at=self.stamp(self.start+approach["seconds"]),
                                warning=approach["warning"])
                self.other_starting_stops.append(hint)
        self.endpoint_stops_considered = max(len(access),len(egress))
        destinations = defaultdict(list)
        for s in egress:
            for pid,j in self.r.at[s]:
                if self.r.patterns[pid].drops[j] == 0:
                    destinations[pid].append((j,egress[s]))
        first = defaultdict(list)
        for s,w in access.items():
            for pid,i in self.r.at[s]:
                p = self.r.patterns[pid]
                if p.pickups[i] or i == len(p.stops)-1 or (not self.transfers and pid not in destinations):
                    continue
                if platforms is None:
                    self.collect_earlier_boardings(pid, i, w, [(j,walk) for j,walk in destinations.get(pid,()) if j>i])
                for ride in self.next_rides(pid,i,self.start+w["seconds"]):
                    for j,walk in destinations.get(pid,()):
                        if j>i and ride.serves(j):
                            self.save(w,[(ride,i,j)],None,walk)
                    if self.transfers:
                        for j in range(i+1,len(p.stops)):
                            if not p.drops[j] and ride.serves(j) and ride.arrivals[j] < self.horizon:
                                first[p.stops[j]].append((ride.arrivals[j],pid,w,ride,i,j))
        if self.transfers:
            checked = set()
            if self.endpoint_stops_considered > NEAREST_TRANSFER_PLATFORMS:
                # Protect connections from the nearest platforms. Farther feeders
                # can otherwise take their places in the bounded transfer search.
                near_start = set(list(access)[:NEAREST_TRANSFER_PLATFORMS])
                near_end = set(list(egress)[:NEAREST_TRANSFER_PLATFORMS])
                near_first = {s: [label for label in labels
                                  if self.r.patterns[label[1]].stops[label[4]] in near_start]
                              for s, labels in first.items()}
                near_destinations = {pid: [(j, w) for j, w in ends
                                          if self.r.patterns[pid].stops[j] in near_end]
                                     for pid, ends in destinations.items()}
                self.connect(near_first,near_destinations,checked)
                self.max_transfer_candidates += TRANSFER_CANDIDATES_PER_PASS
            self.connect(first,destinations,checked)
            if self.boarding_forecast and len(self.boarding_forecast.days):
                self.max_transfer_candidates += TRANSFER_CANDIDATES_PER_PASS
                self.connect(first, destinations, checked, pickup_history=True)
            extend(self, first, destinations)
        unverified = self.remaining_direct_links(access, egress) if platforms is None else []
        ranked = sorted(self.itineraries.values(),key=lambda v:v[0])
        alert_choices = ranked
        if self.boarding_forecast:
            revised = self.boarding_forecast.rank(ranked, joint=True)
            if revised is not ranked:
                # Compare just-due buses with the revised feasible arrivals
                # shown to the passenger. Keep all original fallbacks otherwise.
                alert_choices = revised
            ranked = revised
        distinct = self.distinct_choices(ranked)
        policy = None
        requested_limit = self.limit
        if self.preference == "balanced":
            # A request for just the recommendation needs the same alternatives
            # for the pickup check as a passenger opening the five-card map.
            if self.boarding_forecast and len(self.boarding_forecast.days):
                self.limit = max(5, requested_limit)
            # Route IDs can differ between operators using the same public line.
            # Keep identical passenger choices from filling the visible list.
            named = {}
            for cost, item in distinct:
                calls = tuple((self.r.routes[self.r.patterns[ride.pid].route][0],
                               self.r.patterns[ride.pid].stops[i], self.r.patterns[ride.pid].stops[j])
                              for ride, i, j in item[1])
                named.setdefault(calls,(cost,item))
            distinct = list(named.values())
            choices = [(arr-self.start,walk,len(item[1])-1) for (arr,walk),item in distinct]
            indexes, policy = balanced_selection(choices,self.limit)
            selected = [distinct[i] for i in indexes]
            if self.boarding_forecast:
                revised = self.boarding_forecast.prefer_evidence(selected,distinct)
                revised = self.boarding_forecast.compare_platforms(revised,distinct)
                revised = self.boarding_forecast.prefer_regular(revised,distinct,self.render_feasible)
                revised = self.boarding_forecast.compare_first_services(revised,distinct)
                for label in ("less_walking_index","faster_index"):
                    if label in policy:
                        item = selected[policy.pop(label)][1]
                        position = next((i for i,e in enumerate(revised) if e[1] is item),None)
                        if position is not None:
                            policy[label] = position
                selected = revised
                policy["primary_count"] = min(3,len(selected))
        else:
            selected = distinct[:self.limit]
            if self.limit > 1 and selected and all(len(item[1][1]) > 1 for item in selected):
                direct = next((item for item in distinct if len(item[1][1]) == 1),None)
                if direct:
                    selected[-1] = direct
        plans = [self.render_feasible(item) for _,item in selected]
        if platforms is not None:
            return {"journeys": plans}
        # A one-result API request still needs a fallback. Also keep a mapped
        # competitor if all shortlisted walks rely on an uncertain crossing.
        if plans and (connections.priority(plans[0])[1] or
                      connections.conflict(self, selected[0][1], plans[0])):
            used = {id(item) for _,item in selected}
            for entry in distinct:
                approach, _, change, end = entry[1]
                if id(entry[1]) in used or any(w.get("possible_barrier") for w in
                                             (approach, *walks(change), end)):
                    continue
                selected.append(entry)
                plans.append(self.render_feasible(entry[1]))
                if len(plans) >= max(5,self.limit+1):
                    break
        if self.boarding_forecast:
            for plan, (_, item) in zip(plans, selected):
                self.boarding_forecast.destination_checks(plan, item)
                branches = self.boarding_forecast.branches.get(id(item))
                if branches:
                    plan["boarding_options"] = [self.render_feasible(branch) for branch in branches]
        original_first = plans[0] if plans else None
        plans = connections.update_choices(self, plans, selected, destinations, policy)[:self.limit]
        if policy is not None:
            show_alternatives(plans, policy)
            ordered = connections.order_for_pickup(plans)
            ordered = transfer_risk.assess(ordered, self.boarding_forecast, self.buffer, rank=True)
            if ordered is not plans:
                # The old walking comparison used positions relative to a different winner.
                policy = {"primary_count": min(3, len(ordered))}
                plans = ordered
            if requested_limit < self.limit:
                plans = plans[:requested_limit]
                if any(policy.get(k, -1) >= len(plans) for k in ("faster_index","less_walking_index")):
                    policy = {}
                policy["primary_count"] = min(3,len(plans))
                self.limit = requested_limit
        else:
            transfer_risk.assess(plans, self.boarding_forecast, self.buffer, rank=False)
        warnings = []
        if plans and plans[0].get("connection_update", {}).get("status") == "no_replacement":
            warnings.append("The first journey depends on an early bus. Atlas found no later connection within your search limits.")
        if plans and any(leg["mode"] == "walk" and leg.get("distance_m", 0) > 1100
                         for leg in (plans[0]["legs"][:1] + plans[0]["legs"][-1:])):
            warnings.append("The first option includes a longer walk of over 1.1 km. Check both walks below.")
        if any(leg.get("estimated") for p in plans for leg in p["legs"]):
            warnings.append("Some walks have no mapped path. Check access and crossings before relying on these times.")
        if not plans and (not access or not egress):
            warnings.append("No mapped walking connection to a serviced stop within the endpoint walking limit.")
        elif not plans:
            warnings.append("No catchable itinerary found within the search time, walking and transfer limits.")
        if any(re.search(r"SPL|SPECIAL",leg.get("route",""),re.I) for p in plans for leg in p["legs"]):
            warnings.append("Special service appears in these results. Confirm eligibility with the operator.")
        alerts = self.boarding_alerts(access, destinations, alert_choices)
        platform_options = self.nearby_platform_options(unverified)
        result = self.result(plans,warnings,alerts,platform_options)
        if plans:
            if (plans[0] is original_first and self.boarding_forecast and self.preference == "balanced"
                    and not plans[0].get("boarding_options")):
                result["other_exits"] = [
                    alternative_exit(plans[0], self.render_feasible(item), routes)
                    for item, routes in self.boarding_forecast.other_exits(plans[0], ranked)
                ]
            fastest = min(plan["duration_seconds"] for plan in plans)
            nearby = self.direct_near_exit(access, egress, fastest)
            if nearby:
                result["nearby_alighting_option"] = nearby
        if policy is not None:
            result["balanced_choices"] = policy
        return result

    def direct_near_exit(self, access, egress, fastest):
        """Show a competitive direct bus separately when the last walk is unknown."""
        ends = defaultdict(list)
        radius = min(NEARBY_ALIGHTING_RADIUS_M, self.max_walk)
        for metres, stop in self.r._nearby(coords(self.destination), radius):
            if stop in egress or self.walk(self.r.stops[stop], self.destination):
                continue
            for pid, j in self.r.at[stop]:
                if j and not self.r.patterns[pid].drops[j]:
                    ends[pid].append(j)
        candidates = []
        for stop, walk in access.items():
            for pid, i in self.r.at[stop]:
                if pid not in ends or self.r.patterns[pid].pickups[i]:
                    continue
                for ride in self.next_rides(pid, i, self.start + walk["seconds"]):
                    for j in ends[pid]:
                        if j > i and ride.serves(j) and ride.arrivals[j] <= self.horizon:
                            cost = ride.arrivals[j], walk["seconds"]
                            candidates.append((cost, (walk, [(ride,i,j)], None, {"seconds":0})))
        if not candidates:
            return None
        # Evidence is keyed by itinerary identity. Keep partial estimates
        # separate from complete options discarded during ranking.
        forecast = BoardingForecast(self, self.boarding_forecast.history) if self.boarding_forecast else None
        if forecast:
            candidates = forecast.rank(candidates)
        best = None
        for (arrival, walking), item in candidates:
            ride, _, j = item[1][0]
            stop = self.r.stops[self.r.patterns[ride.pid].stops[j]]
            metres = approximate_m(coords(stop), coords(self.destination))
            # Straight-line time is an optimistic screen, never a walking ETA.
            margin = self.start + fastest - arrival
            rank = arrival + metres / 1.25, walking
            if margin > metres / 1.25 and (best is None or rank < best[0]):
                best = rank, item, stop, metres, margin
        if best is None:
            return None
        _, item, stop, metres, margin = best
        journey = self.render(item, end_at_stop=True)
        if forecast:
            forecast.decorate(journey, item)
        return dict(journey=journey, alighting_stop=stop, destination=self.destination,
                    straight_line_distance_m=round(metres), final_walk_budget_seconds=int(margin))

    def recent_live_departures(self, live_candidates, pid, i, ready):
        """Yield direct observations at this boarding platform just before the rider is ready."""
        p = self.r.patterns[pid]
        midnight = int(self.midnight.timestamp())
        asof = int(self.asof.timestamp())
        for offset, day, active in self.days:
            if p.service not in active:
                continue
            indices = live_candidates(pid, p.stops[i], day, midnight + ready - BOARDING_UNCERTAINTY_SECONDS,
                                      midnight + ready - 1, asof)
            for k in set(indices).union(self.instance_boards.get((day,pid,p.stops[i]), ())):
                for ride in self.trip_timelines(pid,k,day,offset,boarding_index=i):
                    if not ride.serves(i) or ride.board_source[i] != "live":
                        continue
                    gap = ready - ride.departures[i]
                    if 0 < gap <= BOARDING_UNCERTAINTY_SECONDS and not self.observed_downstream(day,ride,i):
                        yield day, ride, gap

    def position_passages(self):
        if self._position_passages is None:
            lookup = getattr(self.eta, 'recent_passages', None)
            self._position_passages = lookup(self.asof) if lookup else ()
        return self._position_passages

    def forecast_identity(self, day, ride):
        seen_by = int(self.asof.timestamp())
        if ride.live_run_id:
            runs = self.instances.get((day,ride.trip), ())
            return next(((r.vehicle_id,r.provider_trip) for r in runs if r.live_run_id==ride.live_run_id),None)
        lookup = getattr(self.eta,'forecast_vehicle',None)
        return lookup(day,ride.trip,seen_by) if lookup else None

    def boarding_evidence(self, day, ride, board):
        identity = self.forecast_identity(day,ride)
        lookup = getattr(self.eta,'boarding_position',None)
        age,approaching = lookup(day,ride.pid,board,identity,int(self.asof.timestamp())) if identity and lookup else (None,False)
        return {'service_date':day.isoformat(),'gps_age_seconds':age,'vehicle_approaching':approaching}

    def observed_downstream(self, day, ride, board):
        """A known later passage by this dated run rules out waiting for it at an earlier stop."""
        pattern = self.r.patterns[ride.pid]
        seen_by = int(self.asof.timestamp())
        suffix = pattern.stops[board+1:]
        identity = self.forecast_identity(day,ride)
        if not identity:
            return False
        passed = getattr(self.eta,'passed_platform',None)
        if passed and passed(day,ride.pid,board,identity,seen_by):
            return True
        for row in self.position_passages():
            if (row.get('service_date') == day.strftime('%Y%m%d') and row['route_id'] == pattern.route and
                    (row.get('position_vehicle'),row.get('position_trip')) == identity and
                    seen_by-180 <= row['timestamp'] <= row['received_at'] <= seen_by and
                    row['stop_id'] in suffix and pattern.stops.count(row['stop_id']) == 1):
                return True
        return False

    def boarding_alerts(self, access, destinations, ranked):
        live_candidates = getattr(self.eta, "live_candidates", None)
        if not live_candidates or not ranked:
            return []
        fastest_arrival = ranked[0][0][0]
        candidates = {}
        for stop, walk in access.items():
            ready = self.start + walk["seconds"]
            for pid, i in self.r.at[stop]:
                p = self.r.patterns[pid]
                ends = [(j,w) for j,w in destinations.get(pid, ()) if j > i]
                if p.pickups[i] or not ends:
                    continue
                for day, ride, gap in self.recent_live_departures(live_candidates, pid, i, ready):
                    for j, egress in ends:
                        if not ride.serves(j) or ride.arrivals[j] <= ride.departures[i]:
                            continue
                        # Compare to a bus hypothetically remaining at the platform until the rider was ready.
                        arrival = ride.arrivals[j] + gap + egress["seconds"]
                        if fastest_arrival - arrival < MINIMUM_ALERT_GAIN_SECONDS:
                            continue
                        rank = arrival, walk["seconds"], gap
                        key = day, ride.trip, ride.live_run_id
                        if key in candidates and candidates[key][0] <= rank:
                            continue
                        label = self.r.routes[p.route][0]
                        platform = self.r.stops[stop]
                        unit = "second" if gap == 1 else "seconds"
                        alert = {
                            "route":label, "route_id":p.route, "trip_id":ride.trip,
                            **({"live_run_id":ride.live_run_id} if ride.live_run_id else {}),
                            "platform":platform, "alighting_stop":self.r.stops[p.stops[j]],
                            "predicted_departure":self.stamp(ride.departures[i]), "ready_at":self.stamp(ready),
                            "seconds_before_ready":gap, "access_walk_seconds":walk["seconds"],
                            **self.boarding_evidence(day, ride, i),
                            "source":"live", "catchable":False,
                            "message":f"At {platform['name']}, the live departure estimate for {label} is "
                                      f"{gap} {unit} before your platform arrival. The bus may already have left."
                        }
                        candidates[key] = rank, alert, (walk,ride,i,j,egress)
        alerts = []
        for _,alert,boarding in sorted(candidates.values(),key=lambda item:item[0])[:self.limit]:
            self.add_conditional_itinerary(alert, boarding, ranked)
            alerts.append(alert)
        return alerts

    def add_conditional_itinerary(self, alert, boarding, ranked):
        access, ride, i, j, egress = boarding
        ready = self.start + access["seconds"]
        fallback = None
        for _, item in ranked:
            first, index, _ = item[1][0]
            platform_id = self.r.patterns[first.pid].stops[index]
            if platform_id == alert["platform"]["id"] and first.departures[index] > ready:
                fallback = item
                break
        if fallback is None:
            return
        # This counterfactual is private to the option. Strict search and the original forecasts retain their clocks.
        gap = alert["seconds_before_ready"]
        adjusted = replace(ride, arrivals=[t + gap for t in ride.arrivals], departures=[t + gap for t in ride.departures])
        option = self.render((access, [(adjusted,i,j)], None, egress))
        option.update({"boarding_status":"only_if_bus_is_present", "shift_seconds":gap,
                       "assumption":"If the bus is still boarding when you reach the platform, board immediately. "
                                    "The estimate keeps the predicted ride duration and shifts downstream stop times by the departure difference."})
        alert["conditional_itinerary"] = option
        alert["fallback_itinerary"] = self.render_feasible(fallback)

    def result(self, plans, warnings, alerts=None, platform_options=None):
        return {"origin":self.origin,"destination":self.destination,"departure":self.depart.isoformat(),
                "other_starting_stops":self.other_starting_stops,
                "journeys":plans,"boarding_alerts":alerts or [], "direct_from_nearby_platforms":platform_options or [],
                "earlier_boarding_options":[option for _, option in
                    sorted(self.earlier_boardings.values(),key=lambda item:item[0])],
                "warnings":warnings,"limits":{"max_transfers":self.transfers,
                "horizon_seconds":self.horizon-self.start,"max_walk_m":self.max_walk,
                "transfer_walk_m":self.transfer_walk,"transfer_buffer_seconds":self.buffer,
                "endpoint_stops_considered":self.endpoint_stops_considered,"direct_endpoints":"all_in_walking_radius",
                "max_transfer_candidates":self.max_transfer_candidates},
                "source":"GTFS fixed-route schedule, walking graph and available ETA estimates"}

    def feeder_order(self, arrivals, s, t, distance, pid, i, tail, pickup_history):
        """One directed interchange. Later readiness cannot catch an earlier bus."""
        p = self.r.patterns[pid]
        allowance = int(distance/1.25) + self.buffer
        for rt, arrival in arrivals.items():
            if rt == p.route:
                continue
            # Geometry only screens interchanges. Check the path before using it.
            ready = arrival + allowance
            onward = ready
            if pickup_history:
                onward = self.horizon
                for offset, _, active in self.days:
                    if p.service in active:
                        base = offset + p.departures[i]
                        k = bisect_left(p.starts, ready - base)
                        if k < len(p.starts):
                            onward = min(onward, base + p.starts[k])
            yield onward + tail, rt, s, t, pid, i

    def connect(self, first, destinations, checked, *, pickup_history=False):
        downstream = defaultdict(list)
        for pid, ends in destinations.items():
            if not ends:
                continue
            p = self.r.patterns[pid]
            for i,s in enumerate(p.stops):
                if p.pickups[i]:
                    continue
                # The screening key has no exit index. Its minimum is the
                # same for every feeder. Compute it once, then price every
                # actual exit on the catchable run after checking the transfer.
                tail = min((p.arrivals[j]-p.departures[i]+w["seconds"]
                            for j,w in ends if i < j), default=None)
                if tail is not None:
                    downstream[s].append((pid,i,tail))
        streams = []
        for s,labels in first.items():
            if not labels:
                continue
            if pickup_history:
                supported = []
                for label in labels:
                    shift = self.boarding_forecast.pickup_offset(label)
                    if shift is not None:
                        supported.append((label[0] + shift, label))
                arrivals = sorted(supported, key=lambda row:row[0])
            else:
                arrivals = sorted(((label[0], label) for label in labels), key=lambda row:row[0])
            # The earliest arrival of each line screens interchanges. At each
            # selected interchange we price all of that line's boarding stops.
            unique = {}
            for arrival, label in arrivals:
                pattern = self.r.patterns[label[1]]
                unique.setdefault(pattern.route, arrival)
            if not unique:
                continue
            near = [(0,s)]
            if self.transfer_walk:
                near += [(d,t) for d,t in self.r._nearby(coords(self.r.stops[s]),self.transfer_walk)
                         if t!=s and t in downstream]
            for d,t in near:
                for pid,i,tail in downstream.get(t,()):
                    streams.append(self.feeder_order(unique,s,t,d,pid,i,tail,pickup_history))
        counts, evaluated = Counter(), 0
        # Merge in stable order. Each alighting platform gets its own stream,
        # so a blocked crossing cannot suppress a second, walkable transfer.
        for _,rt,s,t,pid,i in merge(*streams,key=lambda c:c[0]):
            if evaluated >= TRANSFER_CANDIDATES_PER_PASS:
                break
            pair = rt,self.r.patterns[pid].route
            if counts[pair] >= 5:
                continue
            transfer = self.walk(self.r.stops[s],self.r.stops[t],limit=self.transfer_walk)
            if not transfer or transfer["distance_m"]>self.transfer_walk:
                continue
            counts[pair]+=1
            evaluated += 1
            # The rough score selects interchanges. At a selected interchange
            # price each approach, the next feasible onward bus and every exit.
            for arrival,first_pid,access,ride1,board,alight in first[s]:
                if self.r.patterns[first_pid].route != rt:
                    continue
                exits = [(j,walk) for j,walk in destinations[pid] if j > i and
                         (id(ride1),board,alight,pid,i,j) not in checked]
                if not exits:
                    continue
                ready = arrival+transfer["seconds"]+self.buffer
                onward = self.next_rides(pid,i,ready)
                for j,endwalk in exits:
                    checked.add((id(ride1),board,alight,pid,i,j))
                    for ride2 in onward:
                        if ride2.serves(j):
                            self.save(access,[(ride1,board,alight),(ride2,i,j)],transfer,endwalk)

    def stamp(self, seconds):
        return (self.midnight+timedelta(seconds=int(seconds))).isoformat()

    def stop_calls(self, ride, board, alight):
        p = self.r.patterns[ride.pid]
        measures = self.r.shape_measures(ride.pid)
        calls = []
        previous = None
        for k in range(board, alight + 1):
            if k in ride.skipped:
                continue
            seconds = distance = speed = None
            if previous is not None:
                seconds = ride.arrivals[k] - ride.departures[previous]
                if measures[k] is not None and measures[previous] is not None:
                    metres = measures[k] - measures[previous]
                    if metres > 0:
                        distance = round(metres)
                        # Suppress unstable speeds on collapsed/short shape links or unrealistic clock jumps.
                        if metres >= 50 and seconds >= 5 and 3.6 * metres / seconds <= 100:
                            speed = round(3.6 * metres / seconds, 1)
            calls.append({"stop_id":p.stops[k], "arrival":self.stamp(ride.arrivals[k]),
                          "departure":self.stamp(ride.departures[k]), "source":ride.board_source[k],
                          "preceding_segment_seconds":seconds, "path_distance_m":distance,
                          "estimated_speed_kmh":speed})
            previous = k
        return calls

    def render_feasible(self, item):
        plan = self.render(item)
        if self.boarding_forecast:
            self.boarding_forecast.decorate(plan, item)
        if plan["transfers"] == 0 and plan.get("reliability", {}).get("source") != "gps_passage_history":
            services = self.same_platform_services(item)
            if services:
                bus = next(leg for leg in plan["legs"] if leg["mode"] == "bus")
                bus["same_platform_services"] = services
        return plan

    def render(self, item, *, end_at_stop=False):
        access,rides,transfer,egress = item
        legs = []
        cursor = self.start

        def leg(mode,a,b,end,geo,source,**extras):
            nonlocal cursor
            legs.append({"mode":mode,"from":a,"to":b,"departure":self.stamp(cursor),"arrival":self.stamp(end),
                         "seconds":int(end-cursor),"geometry":geo,"source":source,**extras})
            cursor = end

        def walk_leg(a,b,walk):
            detail={k:walk[k] for k in ("distance_m","includes_arterial_without_mapped_sidewalk",
                                         "origin_snap_m","destination_snap_m","uses_steps",
                                         "inferred_crossing_access_m","estimated","warning","straight_line_m",
                                         "detour_factor","assumed_pace_m_s","alternate_snap","possible_barrier") if k in walk}
            leg("walk",a,b,cursor+walk["seconds"],walk["geometry"],walk["source"],**detail)

        for n,(ride,i,j) in enumerate(rides):
            p = self.r.patterns[ride.pid]
            a, b = self.r.stops[p.stops[i]], self.r.stops[p.stops[j]]
            walk = walks(transfer)[n-1] if n else access
            previous = legs[-1]["to"] if n else self.origin
            if walk["seconds"] or previous["id"]!=a["id"]:
                walk_leg(previous,a,walk)
            if ride.departures[i] > cursor:
                leg("wait",a,a,ride.departures[i],[list(coords(a))],ride.board_source[i],
                    transfer_buffer_seconds=self.buffer if n else 0)
            points,index,geo_source = self.r._geometry(ride.pid)
            geometry = points[index[i]:index[j]+1]
            if len(geometry) < 2:
                geometry = [list(coords(a)),list(coords(b))]
                geo_source = "ordered_stops"
            sources = dict(Counter(ride.sources[i+1:j+1]))
            name,agency = self.r.routes.get(p.route,(p.route,""))
            leg("bus",a,b,ride.arrivals[j],geometry,", ".join(sorted(sources)),route_id=p.route,route=name,
                agency=agency,trip_id=ride.trip,geometry_source=geo_source,model_sources=sources,
                **({"live_run_id":ride.live_run_id} if ride.live_run_id else {}),
                **self.position_evidence(ride),
                **self.origin_evidence(ride),
                stop_count=sum(k not in ride.skipped for k in range(i+1,j+1)),
                calls=self.stop_calls(ride,i,j),
                stops=[self.r.stops[p.stops[k]] for k in range(i,j+1) if k not in ride.skipped],
                skipped_stops=[self.r.stops[p.stops[k]] for k in range(i,j+1) if k in ride.skipped])
        end = legs[-1]["to"]
        if not end_at_stop and (egress["seconds"] or end["id"]!=self.destination["id"]):
            walk_leg(end,self.destination,egress)
        totals = Counter()
        for l in legs:
            totals[l["mode"]]+=l["seconds"]
        return {"departure":self.stamp(self.start),"arrival":self.stamp(cursor),
                "duration_seconds":int(cursor-self.start),"transfers":len(rides)-1,
                "walk_seconds":totals["walk"],"wait_seconds":totals["wait"],
                "access_walk_seconds":access["seconds"],"transfer_walk_seconds":total_walk(transfer),
                "egress_walk_seconds":egress["seconds"],
                "ride_seconds":totals["bus"],"legs":legs}
