"""Optional acceleration for the 400 m directed platform search.

Only times are cached. Rebuild the actual walking directions for any connection
that survives the timetable search. Ignore an index built for a different map.
"""
import gzip
import hashlib
import json
from pathlib import Path

RADIUS = 400
NAME = "platform-walk-times.json.gz"


def fingerprint(router):
    walk = router.walking
    h = hashlib.sha256()
    h.update(f"1/{RADIUS}/{walk.use_crossing_access}".encode())
    h.update(Path(__file__).with_name("walking.py").read_text(encoding="utf8").encode())
    for path in sorted(walk.data_dir.glob("walk*")):
        if path.suffix in (".npz", ".json"):
            h.update(path.name.encode())
            if path.suffix == ".json":
                h.update(path.read_text(encoding="utf8").encode())
            else:
                with path.open("rb") as f:
                    h.update(hashlib.file_digest(f,"sha256").digest())
    for s in sorted(router.at):
        a = router.stops[s]
        h.update(repr((s, a["lat"], a["lon"])).encode())
    return h.hexdigest()


def load(router):
    directory = getattr(router.walking, "data_dir", None)
    if directory is None or not (directory / NAME).is_file():
        return {}
    try:
        with gzip.open(directory / NAME, "rt", encoding="utf8") as f:
            data = json.load(f)
        if data["fingerprint"] == fingerprint(router):
            return data["platforms"]
    except (OSError, EOFError, ValueError, KeyError):
        pass
    return {}


def build(router):
    from .router import coords
    walking = router.walking
    platforms = {}
    signature = fingerprint(router)
    for stop in sorted(router.at):
        a = coords(router.stops[stop])
        neighbours = []
        for _, target in router._nearby(a, RADIUS):
            b = coords(router.stops[target])
            if a == b:
                continue
            w = walking.route(a, b, max_distance_m=RADIUS)
            if w is None:
                estimate = getattr(walking, "planning_estimate", None) or walking.gap_estimate
                w = estimate(a, b, max_distance_m=RADIUS)
            if w and w["distance_m"] <= RADIUS:
                neighbours.append((target, int(w["seconds"]), int(bool(w.get("estimated")))))
        platforms[stop] = neighbours
    if fingerprint(router) != signature:
        raise RuntimeError("Map changed while indexing. Rebuild with the current map.")
    payload = json.dumps(dict(fingerprint=signature, platforms=platforms), separators=(",",":"))
    return gzip.compress(payload.encode(), compresslevel=9, mtime=0)
