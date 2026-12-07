"""Read the pinned OSM PBF into a compact, auditable street subset without loading the full graph."""

import gzip
import hashlib
import itertools
import json
import zlib

import numpy as np
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

SOURCE = "66d5470f8fe1bce0b8820e8b99000c6b"


def message():
    # OSM PBF schema. Ignore changesets, history and relations here. Protection
    # against restricted multipolygon boundaries comes from walk-approaches.npz.
    file = descriptor_pb2.FileDescriptorProto(name="street.proto", syntax="proto2")
    types = {"i": 3, "s": 18, "u": 13, "n": 5, "b": 12}
    for name, fields in {
        "Strings": [("v", 1, "b*")],
        "Dense": [("id", 1, "s*"), ("lat", 8, "s*"), ("lon", 9, "s*"), ("kv", 10, "n*")],
        "Way": [("id", 1, "i"), ("keys", 2, "u*"), ("vals", 3, "u*"), ("refs", 8, "s*")],
        "Node": [("id", 1, "s"), ("keys", 2, "u*"), ("vals", 3, "u*"), ("lat", 8, "s"), ("lon", 9, "s")],
        "Group": [("node", 1, "Node*"), ("dense", 2, "Dense"), ("way", 3, "Way*")],
        "Block": [
            ("strings", 1, "Strings"),
            ("group", 2, "Group*"),
            ("granularity", 17, "n"),
            ("lat_offset", 19, "i"),
            ("lon_offset", 20, "i"),
        ],
    }.items():
        msg = file.message_type.add(name=name)
        for field, number, spec in fields:
            kind = spec.rstrip("*")
            f = msg.field.add(
                name=field, number=number, type=types.get(kind, 11), label=3 if spec.endswith("*") else 1
            )
            if kind not in types:
                f.type_name = "." + kind
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("Block"))


def var(b, i):
    x = 0
    shift = 0
    while True:
        v = b[i]
        i += 1
        x |= (v & 127) << shift
        if v < 128:
            return x, i
        shift += 7


def fields(b):
    i = 0
    while i < len(b):
        k, i = var(b, i)
        if k % 8 == 2:
            n, i = var(b, i)
            v = b[i : i + n]
            i += n
        elif k % 8 == 0:
            v, i = var(b, i)
        else:
            raise ValueError(k)
        yield k // 8, v


def blocks(path):
    cls = message()
    with path.open("rb") as f:
        while size := f.read(4):
            meta = dict(fields(f.read(int.from_bytes(size, "big"))))
            blob = dict(fields(f.read(meta[3])))
            if meta[1] != b"OSMData":
                continue
            obj = cls.FromString(blob[1] if 1 in blob else zlib.decompress(blob[3]))
            if obj.lat_offset or obj.lon_offset or obj.granularity not in (0, 100):
                raise ValueError("Unexpected decimal scale in pinned source")
            yield obj


def extract(source, dest):
    with source.open("rb") as f:
        if hashlib.file_digest(f, "md5").hexdigest() != SOURCE:
            raise ValueError("Use the pinned 1 November Northern Zone extract")
    dest.mkdir(exist_ok=True, parents=True)
    groups = []
    ids = None

    def collect_nodes(dense, strings, fp):
        lat = np.cumsum(np.fromiter(dense.lat, dtype="i8"))
        lon = np.cumsum(np.fromiter(dense.lon, dtype="i8"))
        keep = (lat >= 282500000) & (lat <= 289600000) & (lon >= 767800000) & (lon <= 775500000)
        if not keep.any():
            return
        node_ids = np.cumsum(np.fromiter(dense.id, dtype="i8"))
        groups.append(np.column_stack((node_ids[keep], lat[keep], lon[keep])))
        if len(dense.kv):
            kv = np.fromiter(dense.kv, dtype="i4")
            ends = np.flatnonzero(kv == 0)
            assert len(ends) == len(node_ids)
            starts = np.r_[0, ends[:-1] + 1]
            for i in np.flatnonzero(keep & (ends > starts)):
                vals = kv[starts[i] : ends[i]]
                t = {strings[k]: strings[v] for k, v in zip(vals[::2], vals[1::2])}
                if set(t) & {
                    "highway",
                    "crossing",
                    "crossing:markings",
                    "barrier",
                    "access",
                    "foot",
                    "railway",
                    "ford",
                }:
                    print(json.dumps([int(node_ids[i]), t], separators=(",", ":")), file=fp)

    with (
        gzip.open(dest / "nodes.jsonl.gz", "wt", compresslevel=1) as nf,
        gzip.open(dest / "ways.jsonl.gz", "wt", compresslevel=1) as wf,
    ):
        for j, block in enumerate(blocks(source)):
            if j % 500 == 0:
                print("block", j, flush=True)
            strings = [s.decode("utf8") for s in block.strings.v]
            for g in block.group:
                if g.node:
                    raise ValueError("Unexpected non-dense source nodes")
                if len(g.dense.id):
                    collect_nodes(g.dense, strings, nf)
                if not g.way:
                    continue
                if ids is None:
                    table = np.concatenate(groups)
                    groups.clear()
                    assert np.all(np.diff(table[:, 0]) > 0)
                    np.save(dest / "coords.npy", table)
                    ids = np.ascontiguousarray(table[:, 0])
                    del table
                    print("node count", len(ids), flush=True)
                lengths = np.fromiter((len(w.refs) for w in g.way), dtype="i8")
                ends = np.r_[0, np.cumsum(lengths)]
                delta = np.fromiter(itertools.chain.from_iterable(w.refs for w in g.way), dtype="i8")
                whole = np.r_[0, np.cumsum(delta)]
                refs = whole[1:] - np.repeat(whole[ends[:-1]], lengths)
                indices = np.searchsorted(ids, refs)
                mask = ids[np.minimum(indices, len(ids) - 1)] == refs
                hits = np.unique(np.searchsorted(ends[1:], np.flatnonzero(mask), side="right"))
                for i in hits:
                    way = g.way[int(i)]
                    tags = {strings[k]: strings[v] for k, v in zip(way.keys, way.vals)}
                    if not set(tags) & {"highway", "railway", "barrier", "waterway"}:
                        continue
                    nodes = refs[ends[i] : ends[i + 1]].tolist()
                    print(json.dumps([way.id, tags, nodes], separators=(",", ":")), file=wf)
    print("Street extraction complete", flush=True)
