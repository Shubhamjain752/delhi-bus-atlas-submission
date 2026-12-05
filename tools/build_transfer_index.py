"""Precompute directed inter-platform walks for the public Delhi map."""
from pathlib import Path
import gzip
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from transit.router import Router
from transit.transfer_index import NAME, build
from transit.walking import Walking


def main():
    data = ROOT / "data"
    walking = Walking(data, use_crossing_access=True)
    router = Router(ROOT / "delhi_buses_static_gtfs_v1.zip", data, walking, None)
    packed = build(router)
    rows = json.loads(gzip.decompress(packed))["platforms"]
    hints = sum(e for row in rows.values() for _, _, e in row)
    print(len(rows), "platforms,", sum(map(len, rows.values()))-hints, "mapped links,", hints, "estimates")
    (data / NAME).write_bytes(packed)


if __name__ == "__main__":
    main()
