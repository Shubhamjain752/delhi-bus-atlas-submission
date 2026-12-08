"""Search additional changes in rounds, then price each surviving path with the normal predictor.

A label represents being off a bus at a specific platform. Timetable times are
used only to find promising sequences. They never certify a connection in the
returned journey. Keep the original full direct and one-change searches too.
"""
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from heapq import nsmallest

from .transfer_index import RADIUS


def walks(transfer):
    if transfer is None:
        return ()
    return (transfer,) if isinstance(transfer, dict) else transfer


def total_walk(transfer):
    return sum(w["seconds"] for w in walks(transfer))


@dataclass(slots=True)
class Path:
    arrival: int
    walking: int
    access: dict
    first: tuple
    onward: tuple
    routes: tuple

    @property
    def cost(self):
        return self.arrival, self.walking


def links(q, stop):
    """Directed platform links. Cache only across requests using the same map and limits."""
    key = stop, q.transfer_walk, q.allow_estimates
    cache = q.r.change_links
    if key in cache:
        return cache[key]
    a = q.r.stops[stop]
    result = [(stop, q.walk(a, a))]
    if q.transfer_walk == RADIUS and stop in q.r.transfer_index:
        result.extend((target, {"seconds": seconds, "indexed": (stop, target)})
                      for target, seconds, estimated in q.r.transfer_index[stop]
                      if not estimated or q.allow_estimates)
    elif q.transfer_walk:
        for _, target in q.r._nearby((a["lat"], a["lon"]), q.transfer_walk):
            if target == stop:
                continue
            w = q.walk(a, q.r.stops[target], limit=q.transfer_walk)
            if w and w["distance_m"] <= q.transfer_walk:
                result.append((target, w))
    if len(cache) >= 35000:
        cache.clear()
    cache[key] = result
    return result


def ready_platforms(q, frontier, final):
    """For each line, collect places where the passenger could board next."""
    arrivals = defaultdict(list)
    for stop, path in frontier.items():
        if path.arrival + q.buffer > q.horizon:
            continue
        for target, walk in links(q, stop):
            ready = path.arrival + q.buffer + walk["seconds"]
            walking = path.walking + walk["seconds"]
            if ready <= q.horizon:
                arrivals[target].append((ready, walking, path, walk))
    marked = defaultdict(dict)
    for target, paths in arrivals.items():
        paths.sort(key=lambda v:v[:2])
        for pid, i in q.r.at[target]:
            if final is not None and pid not in final:
                continue
            p = q.r.patterns[pid]
            if p.pickups[i] or i == len(p.stops)-1:
                continue
            for candidate in paths:
                if p.route not in candidate[2].routes:
                    marked[pid][i] = candidate
                    break
    return marked


def board(q, p, i, ready):
    """First scheduled run on each active service date, respecting skipped calls."""
    for offset, day, active in q.days:
        if p.service not in active:
            continue
        k = bisect_left(p.starts, ready - offset - p.departures[i])
        while k < len(p.starts):
            start = offset + p.starts[k]
            if start + p.departures[i] > q.horizon:
                break
            skipped = q.exclusions.get((day, p.trips[k]), ())
            if skipped is not None and i not in skipped:
                yield start, skipped
                if not skipped:
                    break
            k += 1


def scan(q, marked, destinations, propagate):
    """Scan each marked pattern once, in stop order. Later boardings can catch faster runs."""
    following, finishes = {}, {}
    for pid, boards in marked.items():
        p = q.r.patterns[pid]
        ends = dict(destinations.get(pid, ()))
        onboard = {}
        for j in range(min(boards), len(p.stops)):
            if onboard and not p.drops[j] and (propagate or j in ends):
                best = min((v for skipped, v in onboard.items() if j not in skipped),
                           key=lambda v:v[:2], default=None)
                if best:
                    start, walking, prev, walk, i = best
                    arrival = start + p.arrivals[j]
                    stop = p.stops[j]
                    advance = propagate and (stop not in following or
                                             (arrival, walking) < following[stop].cost)
                    if arrival <= q.horizon and (advance or j in ends):
                        path = Path(arrival, walking, prev.access, prev.first,
                                    prev.onward + ((walk, pid, i, j),), prev.routes + (p.route,))
                        if advance:
                            following[stop] = path
                        if j in ends:
                            end = ends[j]
                            key = path.routes, stop
                            cost = arrival + end["seconds"], walking + end["seconds"]
                            if key not in finishes or cost < finishes[key][0]:
                                finishes[key] = cost, path, end
            if j in boards:
                ready, walking, prev, walk = boards[j]
                for start, skipped in board(q, p, j, ready):
                    if skipped not in onboard or (start, walking) < onboard[skipped][:2]:
                        onboard[skipped] = start, walking, prev, walk, j
    return following, finishes.values()


def recheck(q, path, end, cache):
    """Rebuild from the first vehicle. A late arrival can force a different onward bus."""
    rides = [path.first]
    changes = []
    for walk, pid, i, j in path.onward:
        last, _, alight = rides[-1]
        if "indexed" in walk:
            a, b = walk["indexed"]
            walk = q.walk(q.r.stops[a], q.r.stops[b], limit=q.transfer_walk)
            if not walk or walk["distance_m"] > q.transfer_walk:
                return
        ready = last.arrivals[alight] + walk["seconds"] + q.buffer
        key = pid, i, ready
        if key not in cache:
            cache[key] = q.next_rides(pid, i, ready)
        ride = min((r for r in cache[key] if r.serves(i) and r.serves(j)
                    and ready <= r.departures[i] <= r.arrivals[j] <= q.horizon),
                   key=lambda r:r.arrivals[j], default=None)
        if ride is None:
            return
        rides.append((ride, i, j))
        changes.append(walk)
    if rides[-1][0].arrivals[rides[-1][2]] + end["seconds"] <= q.horizon:
        return path.access, rides, tuple(changes), end


def extend(q, first, destinations):
    for candidate in continuations(q, first, destinations, q.transfers):
        q.save(*candidate)


def continuations(q, first, destinations, max_changes):
    """Reuse the same dated search for an initial journey and a missed change."""
    if not first or not destinations:
        return
    frontier = {}
    for stop, labels in first.items():
        if labels:
            t, pid, access, ride, i, j = min(labels, key=lambda l:(l[0],l[2]["seconds"]))
            frontier[stop] = Path(t, access["seconds"], access, (ride,i,j), (), (q.r.patterns[pid].route,))
    best = {stop: path.cost for stop, path in frontier.items()}
    cache = {}
    for changes in range(1, max_changes+1):
        final = changes == max_changes
        marked = ready_platforms(q, frontier, destinations if final else None)
        following, finishes = scan(q, marked, destinations, not final)
        # Reserve space for shorter walks and distinct lines on crowded corridors.
        # Include the first round too, which can recover a missed one-change pair.
        by_time = nsmallest(48, finishes, key=lambda x:x[0])
        easier = nsmallest(16, finishes, key=lambda x:sum(x[0]))
        seen = set()
        for _, path, end in by_time + easier:
            if id(path) not in seen:
                seen.add(id(path))
                candidate = recheck(q, path, end, cache)
                if candidate is not None:
                    yield candidate
        frontier = {s: p for s,p in following.items() if s not in best or p.cost < best[s]}
        if not frontier:
            break
        best.update((s,p.cost) for s,p in frontier.items())
