"""Index one complete field recording. The original 3 December study remains the default."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
from numba import types
from numba.typed import Dict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.fleet_gps import FIX
from tools.index_journey_gps import identify, platform_grid
from transit.live import protobuf
from transit.schedule import cache_schedule

DAY = "2026-12-03"
FIRST_RECEIPT, LAST_RECEIPT = 1796256579, 1796263479
RECORDINGS = {
    DAY: (231, FIRST_RECEIPT, LAST_RECEIPT),
    "2026-11-22": (372, 1795337310, 1795346988),
    "2026-11-23": (235, 1795403206, 1795410289),
    "2026-11-24": (286, 1795520398, 1795529099),
}


def positions(files):
    messages = protobuf()
    buses, trips = {}, {}
    for receipt, path in files:
        feed = messages.FeedMessage.FromString(gzip.decompress(path.read_bytes()))
        for entity in feed.entity:
            if not entity.HasField("vehicle"):
                continue
            v = entity.vehicle
            bus, trip, route = v.vehicle.id, v.trip.trip_id, v.trip.route_id
            if not (bus and trip and route.isdecimal() and v.timestamp and 0 <= receipt-v.timestamp <= 90
                    and v.HasField("position")):
                continue
            lat, lon = v.position.latitude, v.position.longitude
            if not (27.5 <= lat <= 29.8 and 76.5 <= lon <= 78):
                continue
            if trip not in trips:
                match = re.fullmatch(r"\d+_(\d{2})_(\d{2})", trip)
                minute = int(match[1])*60 + int(match[2]) if match else -1
                trips[trip] = (len(trips)+1, minute)
            trip_index, minute = trips[trip]
            yield (buses.setdefault(bus,len(buses)+1), trip_index, int(route), minute,
                   int(v.timestamp), receipt, lat, lon)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--atlas", type=Path, default=ROOT)
    parser.add_argument("--day", choices=sorted(RECORDINGS), default=DAY)
    args = parser.parse_args()
    count, start, end = RECORDINGS[args.day]
    files = sorted((int(p.name.split("-")[1]),p) for p in args.recording.glob("positions-*.pb.gz"))
    files = [(t,p) for t,p in files if start <= t <= end]
    if len(files) != count or files[0][0] != start or files[-1][0] != end:
        raise ValueError("Expected the complete original recording")
    schedule = cache_schedule(args.atlas/"delhi_buses_static_gtfs_v1.zip", args.atlas/"data")
    grid = platform_grid(schedule)
    fixes = np.array(list(positions(files)), dtype=FIX)
    fixes = fixes[np.lexsort((fixes["bus"],fixes["obs"]))]
    state = Dict.empty(types.uint64,types.UniTuple(types.int64,7))
    hits = identify(fixes,grid,state,np.zeros(1,dtype=np.int64))
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output/(args.day+".npz")
    with target.open("xb") as f:
        names = ("route","stop","track","lower","upper","minute")
        np.savez_compressed(f, **{k:hits[:,i] for i,k in enumerate(names)})
    info = dict(day=args.day, files=len(files), from_receipt=start, to_receipt=end,
                fresh=len(fixes), passages=len(hits), index_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    with target.with_suffix(".json").open("x",encoding="utf8") as f:
        json.dump(info,f,indent=2)
        f.write("\n")
    print(info)


if __name__ == "__main__":
    main()
