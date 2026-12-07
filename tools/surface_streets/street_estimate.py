"""Exploratory offline street allowance. Never use this as walking directions.

The two sides of an unconfirmed arterial are separate. A genuine shared OSM
node lets a side street join only its facing curb. Switching sides requires a
marked pedestrian crossing on that node. Carriageway geometry is retained for
auditing only. This cannot establish the presence of pavement or a public path.
"""

import heapq
import itertools
import math
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from tools.build_walk import MAJOR, barrier_way, blocked_node, foot_directions
from tools.build_walk_access import surface_street
from transit.walking import (
    MAX_SNAP,
    ORIGIN,
    SCALE,
    SPEED,
    SegmentIndex,
    SurfaceAccess,
    cross,
    osm_coordinates,
    project,
)

from .extract import SOURCE
from .street_store import Store

MOTOR = {
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "unclassified",
    "road",
    "living_street",
    "service",
}
TAU = 2 * math.pi


def unknown(t):
    if t.get("highway") not in ("primary", "secondary") or t.get("oneway") not in (
        "yes",
        "1",
        "true",
        "-1",
    ):
        return 0
    if not surface_street(dict(t, highway="residential")):
        return 0
    # Test only roads omitted from the original pedestrian graph and lacking
    # sidewalk information. Keep explicit prohibitions and mapped sidepaths out.
    if foot_directions(t) or any(
        "sidewalk" + suffix in t for suffix in ("", ":both", ":left", ":right")
    ):
        return 0
    if t.get("junction") in ("roundabout", "circular") or t.get("motorroad") == "yes":
        return 0
    if t.get("access") in ("destination", "delivery", "customers", "permissive", "permit") or t.get(
        "service"
    ):
        return 0
    return foot_directions(dict(t, oneway="no"))


def marked(t):
    return (
        t.get("highway") == "crossing"
        and t.get("crossing") not in ("no", "unmarked", "informal")
        and (
            t.get("crossing") in ("traffic_signals", "marked", "zebra", "pelican", "toucan")
            or t.get("crossing:signals") == "yes"
            or t.get("crossing:markings") not in (None, "no", "unknown")
        )
    )


def angle(v):
    return math.atan2(v[1], v[0]) % TAU


def sector(rays, theta):
    return 0 if not rays else bisect_right(rays, theta % TAU) % len(rays)


def signed_offset(p, a, b):
    d = b - a
    f = max(0.0, min(1.0, float(np.dot(p - a, d) / np.dot(d, d))))
    q = a + f * d
    return f, q, float(np.linalg.norm(p - q)), float(cross(d, p - a) / np.linalg.norm(d))


class Guard:
    def __init__(self, folder):
        with np.load(folder / "walk.npz") as f:
            bars = f["barriers"]
            self.access = SurfaceAccess(folder / "walk-approaches.npz", SOURCE, len(f["edges"]))
        self.p = osm_coordinates(bars[:, :2])
        self.q = osm_coordinates(bars[:, 2:])
        self.index = SegmentIndex(project(bars[:, :2]), project(bars[:, 2:]))

    def blocked(self, x, y, *, own=None, meetings=None):
        a, b = project([x, y])
        ii = self.index.nearby((a + b) / 2, np.linalg.norm(b - a) / 2)
        a, b = osm_coordinates([x, y])
        p, q = self.p[ii], self.q[ii]
        if own is not None:
            u, v = osm_coordinates(own)
            same = ((p == u) & (q == v)).all(axis=1) | ((p == v) & (q == u)).all(axis=1)
            if same.sum() != 1:
                return True
            p, q = p[~same], q[~same]
        hit = ((np.maximum(p, q) >= np.minimum(a, b)) & (np.minimum(p, q) <= np.maximum(a, b))).all(
            axis=1
        )
        hit &= np.sign(cross(b - a, p - a)) * np.sign(cross(b - a, q - a)) <= 0
        hit &= np.sign(cross(q - p, a - p)) * np.sign(cross(q - p, b - p)) <= 0
        for u, v in zip(p[hit], q[hit]):
            if meetings is None:
                return True
            # A source edge may meet a barrier at a genuine shared junction.
            # Its node sectors separately control which exits can be used.
            if not any(tuple(j) in meetings.get(tuple(i), ()) for i, j in ((u, v), (v, u))):
                return True
            if cross(b - a, v - u) == 0:
                dots = sorted((int(np.dot(u - a, b - a)), int(np.dot(v - a, b - a))))
                if min(dots[1], int(np.dot(b - a, b - a))) > max(dots[0], 0):
                    return True
        return self.access.blocked(x, y)


@dataclass
class Edge:
    way: int
    a: int
    b: int
    direction: int
    uncertain: bool
    split: bool
    name: str


class Streets:
    def __init__(self, folder, cache):
        self.store = Store(cache)
        self.guard = Guard(folder)

    def trace(
        self, origin, destination, limit, *, strict_junctions=False, relax_sides=False, side_margin=1.0
    ):
        pins = np.asarray([origin, destination])
        if pins.shape != (2, 2) or not np.isfinite(pins).all():
            return None
        direct = float(np.linalg.norm(project(origin) - project(destination)))
        if direct < 1 or direct > min(800, limit) or not 0 < limit <= 2000:
            return None
        # A path within the cap must stay inside both endpoint-radius boxes.
        lo = pins.max(axis=0) - (limit + 80) / SCALE
        hi = pins.min(axis=0) + (limit + 80) / SCALE
        coords, nt, ways = self.store.window(lo, hi)
        xy = {i: project(p) for i, p in coords.items()}
        rays = defaultdict(list)
        forbidden = {i for i, t in nt.items() if blocked_node(t)}
        adjacent = defaultdict(set)
        edges = []
        major_near = [math.inf, math.inf]
        points = project(pins)
        for wid, t, refs in ways:
            highway = t.get("highway", "").removesuffix("_link")
            major = highway in MAJOR
            surface = t.get("bridge") in (None, "no") and t.get("tunnel") in (None, "no")
            divides = surface and (major or (strict_junctions and highway in MOTOR))
            if surface and barrier_way(t) and not major:
                forbidden.update(refs)
            normal = foot_directions(t) if surface_street(t) else 0
            extra = unknown(t) if not normal else 0
            if not (normal or extra or divides):
                continue
            name = t.get("name", t.get("highway", ""))
            for a, b in zip(refs, refs[1:]):
                if a is None or b is None or np.array_equal(xy[a], xy[b]):
                    continue
                if divides:
                    v = xy[b] - xy[a]
                    rays[a].append(angle(v))
                    rays[b].append(angle(-v))
                    if major:
                        adjacent[a].add(b)
                        adjacent[b].add(a)
                        for k, p in enumerate(points):
                            major_near[k] = min(major_near[k], signed_offset(p, xy[a], xy[b])[2])
                if normal or extra:
                    edges.append(Edge(wid, a, b, normal or extra, bool(extra), bool(divides), name))
        if not relax_sides and min(major_near) < side_margin:
            return None
        crossings = set()
        for n, values in list(rays.items()):
            values = sorted(set(values))
            if len(values) == 1:
                values = sorted([values[0], (values[0] + math.pi) % TAU])
            if len(values) == 2 and marked(nt.get(n, {})):
                crossings.add(n)
                values = []
            rays[n] = [] if relax_sides else values
        graph = defaultdict(list)
        start = ("start",)
        end = ("finish",)
        arcs = []

        def link(u, v, d, e=None, side=0, snap=None):
            graph[u].append(len(arcs))
            arcs.append((u, v, d, e, side, snap))

        for ix, e in enumerate(edges):
            a, b = e.a, e.b
            if a in forbidden or b in forbidden:
                continue
            u, v = xy[a], xy[b]
            theta = angle(v - u)
            length = float(np.linalg.norm(v - u))
            own = (coords[a], coords[b]) if e.uncertain else None
            for side in (1, -1) if e.split and not relax_sides else (0,):
                source = (a, sector(rays.get(a), theta + side * 1e-7))
                target = (b, sector(rays.get(b), theta + math.pi - side * 1e-7))
                chain = [(0.0, source), (1.0, target)]
                for k, p in enumerate(points):
                    if np.any(p < np.minimum(u, v) - MAX_SNAP) or np.any(
                        p > np.maximum(u, v) + MAX_SNAP
                    ):
                        continue
                    f, q, d, offset = signed_offset(p, u, v)
                    if d > MAX_SNAP:
                        continue
                    if side and (side * offset < side_margin or not 0 < f < 1):
                        continue
                    projected = q / SCALE + ORIGIN
                    if self.guard.blocked(pins[k], projected, own=own):
                        continue
                    at = ("pin", ix, side, k)
                    chain.append((f, at))
                    info = (k, round(d, 1), e.way, round(offset, 1), projected.tolist())
                    if k == 0:
                        link(start, at, d, snap=info)
                    else:
                        link(at, end, d, snap=info)
                chain.sort(key=lambda x: x[0])
                # A projection exactly at a source node can enter or leave
                # that node without traversing a one-way edge backwards.
                for (x, p), (y, q) in zip(chain, chain[1:]):
                    d = (y - x) * length
                    if e.direction & 1 or d < 1e-6:
                        link(p, q, d, e, side)
                    if e.direction & 2 or d < 1e-6:
                        link(q, p, d, e, side)
        # Check the precise obstruction geometry only on proposed street edges.
        # If one fails, remove that entire source segment and route again.
        blocked = set()
        checked = set()
        while True:
            q = [(0.0, 0, start)]
            seen = {start: 0.0}
            parent = {}
            serial = itertools.count(1)
            while q:
                cost, _, u = heapq.heappop(q)
                if u == end:
                    break
                if cost > seen[u]:
                    continue
                for j in graph[u]:
                    _, v, d, e, side, snap = arcs[j]
                    if e and (e.way, e.a, e.b) in blocked:
                        continue
                    value = cost + d
                    if value <= limit and value < seen.get(v, math.inf):
                        seen[v] = value
                        parent[v] = j
                        heapq.heappush(q, (value, next(serial), v))
            if end not in parent:
                return None
            path = []
            node = end
            while node != start:
                arc = arcs[parent[node]]
                path.append(arc)
                node = arc[0]
            path.reverse()
            failed = False
            for _, _, d, e, side, snap in path:
                if not e or d < 1e-6:
                    continue
                key = (e.way, e.a, e.b)
                if key in checked:
                    continue
                checked.add(key)
                pair = coords[e.a], coords[e.b]
                meetings = {
                    tuple(osm_coordinates(coords[n])): {
                        tuple(osm_coordinates(coords[m])) for m in adjacent[n]
                    }
                    for n in (e.a, e.b)
                }
                if self.guard.blocked(*pair, own=pair if e.uncertain else None, meetings=meetings):
                    blocked.add(key)
                    failed = True
            if not failed:
                break
        travelled = [(e, d, side) for _, _, d, e, side, _ in path if e and d > 1e-6]
        through = sorted({u[0] for u, *_ in path if u[0] in crossings})
        signals = sum(
            nt[n].get("crossing") == "traffic_signals" or nt[n].get("crossing:signals") == "yes"
            for n in through
        )
        return dict(
            distance_m=round(seen[end]),
            seconds=round(seen[end] / SPEED + 20 * signals),
            uncertain_ways=sorted({e.way for e, d, s in travelled if e.uncertain}),
            uncertain_metres=round(sum(d for e, d, s in travelled if e.uncertain)),
            way_sequence=list(dict.fromkeys((e.way, e.name, s) for e, d, s in travelled)),
            marked_nodes_passed=through,
            approaches=[a[-1] for a in path if a[-1]],
            nearest_major_m=major_near,
        )
