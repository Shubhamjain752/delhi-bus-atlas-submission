"""Recreate the locked request list using the previous timetable and walk graph only."""
import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import sqlite3
import sys

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))
SEED = 59173041
SCALE = np.array([111195., 111195. * math.cos(math.radians(28.6))])
CLOCKS = ("00:40", "07:45", "09:15", "13:20", "17:45", "19:30")
TYPES = ("busy", "city", "long")
FEED = "delhi_buses_static_gtfs_v1.zip"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def distance(a, b):
    return float(np.linalg.norm((np.asarray(a)-b)*SCALE))


def point(s):
    return tuple(map(float, s.split(",")))


def label(xy):
    return ",".join(f"{v:.6f}" for v in xy)


def draw(checkout, exclusions):
    sys.path.insert(0, str(checkout.resolve()))
    from transit.schedule import cache_schedule
    data = checkout/"data"
    index = cache_schedule(checkout/FEED, data)
    with sqlite3.connect(index.resolve().as_uri()+"?mode=ro", uri=True) as db:
        stops = {str(i):(lat,lon) for i,_,lat,lon in json.loads(dict(db.execute("select * from metadata"))["stops"])}
        patterns = sorted(((len(json.loads(t)), r, tuple(json.loads(s)))
                           for r,s,t in db.execute("select route,stops,trips from patterns")), reverse=True)
    frequent = [p for _,_,p in patterns if len(p) >= 16][:100]
    serving = {}
    for i,(_,_,pat) in enumerate(patterns):
        for s in pat:
            serving.setdefault(s,set()).add(i)
    ids = sorted(serving)
    with np.load(data/"walk.npz", allow_pickle=False) as walk:
        nodes = walk["coords"].astype(float)
    tree = cKDTree(nodes*SCALE)
    pairs = [(point(r["origin"]),point(r["destination"])) for r in exclusions]
    rng = random.Random(SEED)

    def nearby(s):
        angle = rng.uniform(0, 2*math.pi)
        target = np.array(stops[s])*SCALE + rng.uniform(80,350)*np.array([math.sin(angle), math.cos(angle)])
        _, k = tree.query(target)
        return point(label(nodes[k]))

    for day_index,day in enumerate([f"2026-10-{d}" for d in range(25,32)] + ["2026-12-03"]):
        for i in range(24):
            kind = TYPES[(i+day_index)%3]
            band = CLOCKS[i//4] if day_index < 7 else "06:03"
            t = datetime.fromisoformat(day+"T"+band).replace(tzinfo=IST) + timedelta(minutes=rng.randint(-12,12))
            for _ in range(100000):
                if kind == "busy":
                    path = rng.choice(frequent)
                    k = rng.randrange(len(path)-14)
                    a, b = path[k], path[k+rng.randint(4,14)]
                    x, y = [point(label(stops[s])) for s in (a,b)]
                    if not 2000 <= distance(x,y) <= 7000:
                        continue
                else:
                    a,b = rng.sample(ids,2)
                    if kind == "long" and serving[a] & serving[b]:
                        continue
                    lo,hi = (4000,12000) if kind == "city" else (13000,28000)
                    if not lo-800 <= distance(stops[a],stops[b]) <= hi+800:
                        continue
                    x, y = nearby(a), nearby(b)
                    if not lo <= distance(x,y) <= hi or any(not 30 <= distance(stops[s],v) <= 450
                                                            for s,v in ((a,x),(b,y))):
                        continue
                prior = np.asarray(pairs)
                if any(np.any((np.linalg.norm((prior[:,0]-u)*SCALE,axis=1)<=200) &
                              (np.linalg.norm((prior[:,1]-v)*SCALE,axis=1)<=200)) for u,v in ((x,y),(y,x))):
                    continue
                pairs.append((x,y))
                break
            else:
                raise RuntimeError("Could not draw an eligible request")
            yield dict(id=f"fresh-{day}-{i+1:02}", sample="fresh", kind=kind, band=band,
                       origin=label(x),destination=label(y),depart=t.isoformat(),
                       straight_m=round(distance(x,y)),anchor_from=a,anchor_to=b)


def diagnostic(path):
    rows = {(r["id"],r["arm"]):r for r in read(path) if r["sample"] == "test"}
    for (key,arm),r in sorted(rows.items()):
        if arm == "raftaar" and r["plan"] and not rows[key,"joint_final"]["plan"]:
            yield dict(id=key,sample="diagnostic",kind=r["kind"],band=r["band"],origin=r["origin"],
                       destination=r["destination"],depart=r["depart"],
                       straight_m=round(distance(point(r["origin"]),point(r["destination"]))),
                       anchor_from="",anchor_to="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--docs",type=Path,default=ROOT/"docs")
    args = parser.parse_args()
    cases = list(draw(args.previous,read(args.docs/"december-exclusions.csv")))
    misses = list(diagnostic(args.docs/"joint-comparison.csv"))
    if len(cases) != 192 or len(misses) != 21:
        raise ValueError("Incorrect panel sizes")
    write(args.output,cases+misses)
    print(hashlib.sha256(args.output.read_bytes()).hexdigest())
