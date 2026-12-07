"""Spatially query source ways and their genuine shared node IDs in small windows."""

import gzip
import json
import sqlite3

import numpy as np


def build(root):
    table = np.load(root / "coords.npy", mmap_mode="r")
    ids = np.ascontiguousarray(table[:, 0])
    db = sqlite3.connect(root / "streets.sqlite")
    db.executescript("""
    PRAGMA journal_mode=OFF;
    PRAGMA synchronous=OFF;
    CREATE TABLE ways (id INTEGER PRIMARY KEY, tags TEXT, refs BLOB);
    CREATE VIRTUAL TABLE boxes USING rtree_i32(id,s,n,w,e);
    CREATE TABLE nodes (id INTEGER PRIMARY KEY, tags TEXT);
    """)
    with gzip.open(root / "nodes.jsonl.gz", "rt") as stream:
        db.executemany(
            "INSERT INTO nodes VALUES (?,?)", ((i, json.dumps(t)) for i, t in map(json.loads, stream))
        )
    with gzip.open(root / "ways.jsonl.gz", "rt") as stream:
        for count, (i, t, refs) in enumerate(map(json.loads, stream)):
            if count % 50000 == 0:
                print("way", count, flush=True)
            nodes = np.asarray(refs, dtype="i8")
            indexes = np.minimum(len(ids) - 1, np.searchsorted(ids, nodes))
            ok = ids[indexes] == nodes
            if not ok.any():
                continue
            coords = table[indexes[ok], 1:]
            lo = coords.min(axis=0)
            hi = coords.max(axis=0)
            indexes[~ok] = -1
            db.execute(
                "INSERT INTO ways VALUES (?,?,?)", (i, json.dumps(t), indexes.astype("<i4").tobytes())
            )
            db.execute(
                "INSERT INTO boxes VALUES (?,?,?,?,?)",
                (i, int(lo[0]), int(hi[0]), int(lo[1]), int(hi[1])),
            )
    db.commit()
    print(
        "ways",
        db.execute("SELECT COUNT(*) FROM ways").fetchone(),
        "nodes",
        db.execute("SELECT COUNT(*) FROM nodes").fetchone(),
    )
    db.close()


class Store:
    def __init__(self, root):
        self.table = np.load(root / "coords.npy", mmap_mode="r")
        self.db = sqlite3.connect((root / "streets.sqlite").resolve().as_uri() + "?mode=ro", uri=True)

    def window(self, lo, hi):
        coords = {}
        ways = []
        ll = np.floor(np.asarray(lo) * 1e7).astype("i8")
        hh = np.ceil(np.asarray(hi) * 1e7).astype("i8")
        rows = self.db.execute(
            """SELECT ways.id,tags,refs FROM boxes JOIN ways ON boxes.id=ways.id
                            WHERE boxes.s<=? AND boxes.n>=? AND boxes.w<=? AND boxes.e>=?""",
            (int(hh[0]), int(ll[0]), int(hh[1]), int(ll[1])),
        )
        for i, t, blob in rows:
            indexes = np.frombuffer(blob, dtype="<i4")
            points = self.table[indexes]
            refs = []
            for idx, (node, lat, lon) in zip(indexes, points.tolist()):
                if idx < 0:
                    refs.append(None)
                    continue
                refs.append(node)
                coords[node] = (lat / 1e7, lon / 1e7)
            ways.append((i, json.loads(t), refs))
        tags = {}
        nodes = list(coords)
        for off in range(0, len(nodes), 500):
            batch = nodes[off : off + 500]
            query = "SELECT id,tags FROM nodes WHERE id IN (" + ",".join("?" * len(batch)) + ")"
            tags.update((i, json.loads(t)) for i, t in self.db.execute(query, batch))
        return coords, tags, ways
