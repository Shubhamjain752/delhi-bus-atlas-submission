"""Index historical minutes in which GPS witnessed a bus at a directed route's platform."""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np


IST = timezone(timedelta(hours=5, minutes=30))


def epoch(day):
    return int(datetime.combine(day, time(), IST).timestamp())


def fit(labels, gtfs, output, start, split, end):
    if not start < split < end or (end-start).days * 1440 >= 65536:
        raise ValueError("Use two nonempty periods totalling fewer than 46 days")
    with gtfs.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    protocol = json.loads((labels / "protocol.json").read_bytes())
    if digest != protocol["official_gtfs_sha256"] or protocol["method"] != "delhi-directed-traversals-v1":
        raise ValueError("Historical positions and timetable do not match")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix="boarding-fit-") as tmp:
        work = Path(tmp)
        day = start
        while day < end:
            path = labels / (str(day) + ".npz")
            receipt = json.loads(path.with_suffix(".json").read_bytes())
            with np.load(path, allow_pickle=False) as rows:
                rid = rows["route"].astype("i8")
                if (receipt["day"] != str(day) or receipt["method"] != protocol["method"]
                        or receipt["labels"] != len(rid)):
                    raise ValueError(f"Training receipt does not match {day}")
                received = rows["received"]
                full = []
                for platform, clock in (("from_stop", "start"), ("to_stop", "end")):
                    stop, when = rows[platform], rows[clock]
                    if np.any((stop < 0) | (stop >= 1 << 32)) or np.any((rid < 0) | (rid >= 32768)):
                        raise ValueError("Invalid route or platform identifier")
                    # A traversal first witnessed after the fit cutoff cannot inform that fit.
                    keep = ((when >= epoch(start)) & (received < epoch(end)) &
                            ((when >= epoch(split)) | (received < epoch(split))))
                    minute = (when[keep] - epoch(start)) // 60
                    full.append((((rid[keep] << 32) + stop[keep]) << 16) + minute)
            unique = np.unique(np.concatenate(full))
            for n in range(32):
                shard = unique[((unique >> 48) % 32) == n]
                with (work / str(n)).open("ab") as f:
                    shard.tofile(f)
            print(day, len(unique), "witnessed route/platform minutes", flush=True)
            day += timedelta(days=1)
        keys, counts, times = [], [], []
        for n in range(32):
            packed = np.unique(np.fromfile(work / str(n), dtype="i8"))
            key, count = np.unique(packed >> 16, return_counts=True)
            keys.extend(key.tolist())
            counts.extend(count.tolist())
            times.append(packed.astype("u2"))
        offsets = np.r_[0, np.cumsum(counts)].astype("i4")
        starts = np.concatenate(times).astype("<u2", copy=False)
        metadata = dict(version=2, minute_encoding="delta16", minutes_sha256=hashlib.sha256(starts).hexdigest(),
                        gtfs_sha256=digest, start=str(start), split=str(split), end=str(end))
        # Platform-specific sequences restart at arbitrary minutes. Unsigned
        # deltas use modulo 65536, preserving the exact original minute values.
        deltas = np.diff(starts, prepend=np.array([0], dtype="<u2")) if len(starts) else starts
        with (work / "ready.npz").open("wb") as f:
            np.savez_compressed(f, keys=np.asarray(keys, dtype="i8"), offsets=offsets,
                                minute_deltas=deltas, metadata=json.dumps(metadata))
        (work / "ready.npz").replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", required=True, type=Path)
    parser.add_argument("--gtfs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 10, 1))
    parser.add_argument("--split", type=date.fromisoformat, default=date(2026, 10, 25))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 1), help="Exclusive end")
    args = parser.parse_args()
    fit(args.labels, args.gtfs, args.output, args.start, args.split, args.end)
