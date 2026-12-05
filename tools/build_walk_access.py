"""Build extra street-level approach checks from the same extract as walk.npz."""

import argparse
from array import array
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.build_walk import NO, below_street_level, blocked_node, foot_directions, inside
from transit.walking import OSM_SCALE, access_tiles


def surface_street(tags):
    """Only ordinary ground-level streets can serve as alternative attachments."""
    return (tags.get('highway') in {'footway', 'pedestrian', 'path', 'living_street',
                                     'service', 'residential', 'unclassified', 'tertiary', 'road'}
            and tags.get('bridge') in (None, 'no') and tags.get('tunnel') in (None, 'no')
            and tags.get('layer', '0') == '0' and tags.get('level', '0') == '0'
            and tags.get('indoor') in (None, 'no') and not below_street_level(tags))


def obstructs(tags):
    return (tags.get('building') not in (None, 'no') or tags.get('natural') == 'water'
            or 'water' in tags or tags.get('access') in NO or tags.get('foot') in NO
            or tags.get('highway') in {'construction', 'motorway', 'motorway_link'}
            or tags.get('barrier') in {'guard_rail', 'city_wall', 'ditch', 'jersey_barrier'})


def write_access(folder, checksum, eligible, obstacles):
    # One copy of each outline plus a compact tile-to-outline lookup. The runtime
    # checks its exact geometry, so a tile containing a building is still usable.
    points, offsets = array('i'), array('i', [0])
    tiles, ids = array('q'), array('i')
    for outline in obstacles:
        xy = np.rint(np.asarray(outline) * OSM_SCALE).astype('i4')
        if len(xy) < 2:
            continue
        for tile in access_tiles(xy.min(axis=0), xy.max(axis=0)):
            tiles.append(tile)
            ids.append(len(offsets) - 1)
        points.frombytes(xy.tobytes())
        offsets.append(len(points) // 2)
    order = np.argsort(tiles, kind='stable')
    np.savez_compressed(folder / 'walk-approaches.npz', source_md5=checksum,
                        eligible=np.asarray(eligible, dtype=bool),
                        points=np.asarray(points).reshape(-1, 2), offsets=np.asarray(offsets),
                        tiles=np.asarray(tiles)[order], ids=np.asarray(ids)[order])


def collect(pbf, coords, edges, eligible):
    import osmium

    boundaries = set()
    for relation in osmium.FileProcessor(str(pbf), osmium.osm.RELATION):
        if obstructs(relation.tags):
            boundaries.update(m.ref for m in relation.members if m.type == 'w' and m.role in ('', 'outer'))
    blocked = set()
    index = 0
    # Keeping all of northern India in the location cache is unnecessary.
    # The pinned graph also drops each segment with either end outside the clip.
    locations = osmium.index.create_map('flex_mem')
    for item in osmium.FileProcessor(str(pbf), osmium.osm.NODE):
        location = item.location
        if not inside(location.lat, location.lon):
            continue
        locations.set(item.id, location)
        if item.tags and blocked_node(item.tags):
            blocked.add(item.id)
            lat, lon = location.lat, location.lon
            d = .000002
            yield [(lat-d, lon-d), (lat-d, lon+d), (lat+d, lon+d),
                   (lat+d, lon-d), (lat-d, lon-d)]
    lookup = osmium.NodeLocationsForWays(locations)
    lookup.ignore_errors()
    ways = osmium.FileProcessor(str(pbf), osmium.osm.WAY).with_filter(lookup)
    for item in ways:
        tags = item.tags
        obstacle = item.id in boundaries or obstructs(tags)
        direction = foot_directions(tags)
        if not (obstacle or direction):
            continue
        previous = None
        outline = []
        allowed = bool(direction and surface_street(tags))
        for node in item.nodes:
            if not node.location.valid():
                if len(outline) > 1:
                    yield outline
                outline = []
                previous = None
                continue
            point = (node.lat, node.lon)
            if obstacle:
                outline.append(point)
            if direction and previous is not None:
                old_id, old_point = previous
                if old_id != node.ref and old_id not in blocked and node.ref not in blocked:
                    a, b = edges[index]
                    if tuple(coords[a]) != old_point or tuple(coords[b]) != point:
                        raise ValueError(f'Walking graph differs from the source at edge {index}')
                    eligible[index] = allowed
                    index += 1
            previous = node.ref, point
        if len(outline) > 1:
            yield outline
    if index != len(edges):
        raise ValueError('Walking graph edge count differs from the source')


def build(pbf, folder):
    checksum = json.loads((folder / 'walk-meta.json').read_text(encoding='utf8'))['input_md5']
    with pbf.open('rb') as stream:
        if hashlib.file_digest(stream, 'md5').hexdigest() != checksum:
            raise ValueError('Use the same OpenStreetMap extract as walk.npz')
    with np.load(folder / 'walk.npz', allow_pickle=False) as data:
        coords, edges = data['coords'], data['edges']
    eligible = np.zeros(len(edges), dtype=bool)
    write_access(folder, checksum, eligible, collect(pbf, coords, edges, eligible))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pbf', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'data')
    args = parser.parse_args()
    build(args.pbf, args.output)
