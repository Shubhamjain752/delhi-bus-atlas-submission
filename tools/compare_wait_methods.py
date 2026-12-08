"""Compare wait calculations for a fixed route at a fixed stop.

Requires separate Raftaar and Promon checkouts and prepared data. This isolates
one calculation. Neither planner gets to choose a better stop or another line.
"""
import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import sys

import numpy as np
from tools.overnight_pickups import load, save


def raftaar_times(rows, checkout):
    sys.path.insert(0, str(checkout.resolve()))
    from raftaar.calendar import daytype
    from raftaar.planner.build import OUT
    from raftaar.planner.raptor import MIN_FREQ
    from raftaar.store import Network

    network = Network()
    with np.load(OUT) as data:
        offsets, serving = data["sp_off"], data["sp_pat"]
        frequency, factor = data["freq"], float(data["alpha"]) * 3600
    patterns = defaultdict(set)
    for i, stop in enumerate(network.stop_id):
        for pid in serving[offsets[i]:offsets[i+1]]:
            patterns[str(network.pat_route[pid]), str(stop)].add(pid)
    for row in rows:
        when = datetime.fromisoformat(row["depart"])
        band = int(daytype(when.timestamp()))
        # No exit is specified. Pool patterns of this line serving the stop,
        # using the published frequency threshold and wait multiplier.
        rates = [frequency[p, band, when.hour] for p in patterns[row["route"], row["stop"]]]
        rate = sum(float(f) for f in rates if f >= MIN_FREQ)
        row["raftaar_s"] = round(factor / rate, 2) if rate else None


def promon_times(rows, checkout, data, gtfs):
    import pandas as pd
    sys.path.insert(0, str(checkout.resolve() / "src"))
    from tsh import common
    from tsh.waitmodel import PassageTimetable

    common.PROCESSED, common.GTFS = data, gtfs
    # Restore the October reconstruction's passage index and call Promon's
    # own wait function. Leave ambiguous stop sequences and missing waits blank.
    model = PassageTimetable.__new__(PassageTimetable)
    model.v = np.load(data / "seconds.npy", mmap_mode="r")
    index = pd.read_parquet(data / "index.parquet")
    model.idx = {(str(x.rid), int(x.seq), x.dt): (int(x.last_idx-x.n), int(x.last_idx))
                 for x in index.itertuples()}
    model.days_of = {kind: [i for i, d in enumerate(common.TRAIN_DAYS) if common.day_type(d) == kind]
                     for kind in ("weekday", "weekend")}
    if sum(end-start for start, end in model.idx.values()) != len(model.v):
        raise ValueError("Promon passage index length mismatch")
    seq = defaultdict(list)
    for p in common.patterns().itertuples():
        seq[str(p.route_id), str(p.stop_id)].append(int(p.seq))
    for row in rows:
        positions = seq[row["route"], row["stop"]]
        when = datetime.fromisoformat(row["depart"]).replace(tzinfo=None)
        row["promon_s"] = model.wait(row["route"], positions[0], when) if len(positions) == 1 else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("predictions", "output", "raftaar", "promon", "history", "gtfs"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    rows = load(args.predictions)
    raftaar_times(rows, args.raftaar)
    promon_times(rows, args.promon, args.history, args.gtfs)
    save(args.output, rows)


if __name__ == "__main__":
    main()
