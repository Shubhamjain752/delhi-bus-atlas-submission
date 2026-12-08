# Delhi pedestrian routing

## When a nearby stop has no mapped approach

Atlas can list the platform under **Know a way to another nearby stop?** The distance there is measured in a straight line. If you know how to get there, choose the stop and enter the time you expect to reach it. The new search starts at that platform. Allow for the approach yourself.

We tested this on [16 approaches](first-bus-walks.csv) where Raftaar could give a walking time and Atlas could not. Both Raftaar and Promon can estimate time from distance alone. Our map checks found disconnected streets, blocked links and pins too far from a mapped street. The new list exposes all 16 stops without drawing an unverified crossing. It covers the start of the journey. A gap at a change or at the destination can still remove an option. [How this affected bus choices](first-bus-comparison.md)

The journey API uses `data/walk.npz` locally. Its network comes from the 1 November 2026 Northern Zone extract and covers the Delhi NCT plus portions of adjoining NCR within latitude 28.25–28.96 and longitude 76.78–77.55. Coverage depends on mapped pedestrian connections. The graph records a single street snapshot for the October GPS replay.

**Map data © OpenStreetMap contributors, distributed under the Open Database License (ODbL) 1.0. Extract by Geofabrik.** The derived pedestrian database is available under the same license. The input URL, checksum, bounds and counts are recorded in `data/walk-meta.json`. [OpenStreetMap attribution and licensing](https://www.openstreetmap.org/copyright) · [Geofabrik Northern Zone](https://download.geofabrik.de/asia/india/northern-zone.html)

## Build

Python 3.12 was used to build the extract. Install the build dependency into the project Python environment and run the builder from the repository root. NumPy and SciPy are runtime dependencies. The builder verifies the pinned source against Geofabrik's published MD5 hash before use.

```powershell
python -m pip install numpy scipy osmium==4.3.2
python tools/build_walk.py --pbf northern-zone-261101.osm.pbf --output data
python tools/build_walk_access.py --pbf northern-zone-261101.osm.pbf --output data
```

Download the [pinned extract](https://download.geofabrik.de/asia/india/northern-zone/northern-zone-261101.osm.pbf) once and pass the same file to both commands. For a newer extract, supply its new `--source-url` and matching `--md5` to the first command. The second builder checks the extract checksum and the endpoints of every edge in order. Both NPZ files load without pickle. The additional `walk-approaches.npz` database carries the same OpenStreetMap attribution and ODbL terms as the graph.

## Estimating a walk

For a street-level pin, Atlas excludes the interior of mapped underground segments when attaching the endpoint. Stairs and underpasses can still be part of the route. The companion `data/walk-surface.json` is built from the same pinned OpenStreetMap extract as `walk.npz`. `data/walk-station-access.json` records the reviewed short pavement approaches at Rajiv Chowk Metro Gate 7. [See the station entrance, place pin and bus platform on the map](rajiv-chowk-walk.md)

The router projects the two pins onto nearby mapped pedestrian segments within 65 m. It checks the short approach lines against mapped walls, railways, waterways and major surface roads, then finds the fastest path through shared OSM nodes. A flyover and the road beneath it connect only where the map contains a shared node. The streets used by cars in one direction may permit pedestrians in both directions. The router respects explicit foot access, foot-specific direction and mapped barriers during graph construction.

Time uses 1.25 m/s on ordinary segments, a 1.5× time multiplier on steps and a 20-second allowance for a through passage at a mapped signalised pedestrian crossing. These are modelling assumptions. Each response includes the total distance, time, geometry, approach distances and a flag when the walk uses an arterial segment with an unconfirmed sidewalk.

The first and last short line are inferred connections. A shelter coordinate on a carriageway, an unmapped median, an indoor concourse, a locked gate or a missing bridge entrance can change the actual walk. Check pedestrian entrances, carriageway side and accessible routes on the ground before using a path as public navigation guidance. The model includes stairs and offers a general walking estimate.

No mapped path is returned for a missing connection or an endpoint outside the snap limit. A `None` result reports what the available map can establish. Multiple bus stop records with the same name may refer to different boarding locations.

## When the nearest street ends

A pin can lie on a short lane that ends before the rest of the mapped streets. Atlas first tries the nearest eligible attachment at each end. When those streets belong to disconnected networks, it can try moving **one attachment** to the nearest eligible street in the other network, within the same 65 m limit. If both ends offer a way in, it tries the smaller combined approach distance first. It keeps the original route whenever the nearest streets already belong to the same network, even if this requires a long detour.

These extra approaches require the matching `walk-approaches.npz` file. It identifies ordinary surface streets and records additional mapped obstacles, including building outlines, water and restricted areas. The router checks both approaches, follows the directed street graph between them and counts the entire distance against the walking limit. It never joins two streets in the middle of a route this way. A returned `alternate_snap` flag marks the changed attachment. The two snap distances give the lengths of the inferred approaches.

OpenStreetMap can omit a fence, crossing restriction, floor level or private entrance. An outline in a relation can be split across several ways. The checks catch intersections with those boundaries and test interiors for individually closed outlines. They cannot certify an approach on the ground.

### A distance estimate when the map runs out

`Walking.gap_estimate` is a separate, optional planning aid. It requires distinct nearby points and at least one street attachment. With the additional map file, each attached end must qualify as a surface street. Atlas rejects a known intervening barrier and refuses to replace a pair that shares a street network with a shorter estimate. Within an 800 m radius it multiplies straight-line distance by 1.3, applies the requested limit to that adjusted length and divides by 1.25 m/s. The multiplier is an assumption. There is no allowance for an unknown detour or crossing delay. The estimate supplies a warning and an empty route line. A passenger needs to establish access independently.

The delivered graph contains 1,155,725 nodes and 1,276,782 mapped segments. In the supplied GTFS v32 feed, 5,813 of 6,862 stops (84.7%) attach to at least one segment within the connector rules. Of these, 3,465 attach to the largest connected group when direction is ignored. An individual stop can attach successfully and still lack a route to another stop. For example, the graph estimates 237 m between Kashmere Gate Metro Gate 3 and Kashmere Gate Terminal (stop IDs 4232 and 4109) and 1,019 m from Nehru Place to Paras Cinema (2559 and 6054). It cannot connect stops 6026 and 4232 at Kashmere Gate. These are network estimates, with no on-site timing measurements.

Run the walking regression checks with `python -m unittest discover -s tests -p "test_walking*.py" -v`. They cover divided-road crossings, barriers, directed foot access, partial-edge routing and published stops near Kashmere Gate and Nehru Place.

## Why the planners disagreed on 15 journeys

In the [recorded comparison](joint-comparison.csv), Raftaar returned a bus plan on 21 test requests where the original Atlas returned none. Six involved two changes. The other **15 journeys** involved 30 walks at the ends and 10 changes. Counting the individual legs matters because either end of one journey can fail.

Raftaar considers boarding and exit platforms within [800 m of a pin](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py). It allows transfers within a [400 m straight-line radius](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/build.py), multiplies distance by 1.3, assumes 1.2 m/s and adds a minute for changing buses. This gives a walking allowance even where the existence and location of a crossing remain unknown.

The original Atlas could map eight of the 30 endpoint walks. Six changes stayed on the same platform. Three changes required mapped detours of 374 m, 1,231 m and 18,752 m, all beyond the original 220 m limit. The longest detour appeared as unavailable in a bounded search. Across the **23 legs with no mapped route**, five lacked an eligible attachment within 65 m at one end. On 18 legs the nearest streets belonged to disconnected networks.

Of those 18 disconnected legs, ten had no common network even when we tried every nearby attachment at both ends under the original rules. Eight had a possible connection. The additional street-level and obstacle checks ruled out six. Trying both ends together under the stricter checks yielded the same two usable paths as changing one end.

| Original request | What the revised map can support |
| --- | --- |
| 28 October, case 38 | A 113 m final walk from Shivaji Stadium Terminal, with a 21.2 m inferred approach to the pin |
| 31 October, case 42 | A 994 m first walk to Central School Lodhi Colony, with a 24.4 m inferred approach from the pin |
| 30 October, case 45 | A 132 m distance estimate to ESI Hospital, without directions |
| 3 December, case 48 | A 224 m distance estimate from Khyber Pass, without directions |

That leaves 19 of the 23 legs without either kind of link. Both newly mapped walks belong to journeys with a change longer than 400 m. **None of the 15 original platform choices has every walk mapped within limits.** Allowing the two distance estimates gives two choices with a walking allowance for every leg. Raising the transfer limit to 400 m admits the 374 m walk but leaves its final walk unresolved.

Reproduce these counts and inspect the revised paths with the commands below. The audit keeps Raftaar's original boarding, change and exit platforms fixed. A different Atlas itinerary may serve the same request. These cases informed the repair and cannot establish performance on new dates.

```powershell
python tools/check_joint_walks.py --nearest-only
python tools/check_joint_walks.py
python tools/check_joint_walks.py --transfer-walk-m 400
```

## Street estimate at Nehru Place

Nehru Place stops 2559 and 2563 sit on opposite sides of Lala Lajpat Rai Marg. The supplied walking graph cannot establish a pedestrian connection. For a rider considering a nearby bus, Atlas can show a separate estimate from the FOSSGIS walking router. Its mapped line follows the two carriageways and joins them at a surface road junction. The public map does not identify a continuous pavement or marked pedestrian crossing there.

The router returned 314.2 metres in each direction on 24 November 2026. Including the roughly one-metre and four-metre links between the stop coordinates and road lines gives about 319 metres, or 4 minutes 15 seconds at 4.5 km/h. Crossing delays are unknown. Atlas keeps this estimate outside its confirmed journey times. A rounded map pin can use it only within three metres of a reviewed stop, on the same side of the mapped road, with a connector clear of mapped barriers.

The evidence file includes both original requests, dates, response hashes, ordered OSM node IDs and the returned coordinates. Re-run the linked foot-profile requests to compare against the current map; a later map can give a different result. [Evidence and source queries](../data/walk-estimates.json) · [Mapped junction](https://www.openstreetmap.org/way/1541278191) · [Routing service](https://routing.openstreetmap.de/) · [OpenStreetMap data licence](https://www.openstreetmap.org/copyright)

## Shivaji Stadium to Rajiv Chowk

The destination makes a difference at this metro station. From Shivaji Stadium bus platform 365, the earlier planner took a passenger through Gate 6 and the underground concourse to reach a map pin above it. For a passenger asking for Gate 7, it approached the gate from inside the station. OpenStreetMap shows stairs there, but has a gap between the top of the stairs and the pavement. [Gate 7 on OpenStreetMap](https://www.openstreetmap.org/node/928610588) · [Underground passage](https://www.openstreetmap.org/way/582355768)

Atlas now approaches Gate 7 from the street. It follows the terminal lane to the signal, turns onto Radial Road 2, uses its marked crossing and allows 26 metres from the near curb to the top of the stairs. That gives 332 metres and 4 min 50 sec. The last 26 metres are an estimate. We checked the two short approaches from the gate to its block's mapped crossings for intervening carriageways, walls, fences and surface buildings. Nobody surveyed the pavement or checked the gate's opening hours. [Radial Road 2 crossing](https://www.openstreetmap.org/way/1234918802) · [Inner Circle crossing](https://www.openstreetmap.org/way/1234918803) · [Approach coordinates and source](../data/walk-station-access.json)

Entering the pin at 28.632986, 77.219374 still means walking to that point in Central Park. Atlas estimates 653 metres and 9 min 7 sec, including about 23 metres from the mapped park path to the pin. It uses the terminal approach and mapped surface crossings. Google Maps returned about 300 metres for the named station and about 500 metres for the coordinate. Walking these paths would establish which public approaches are usable on the day.

The map builder records below-ground segments and street-level subway entrances in `data/walk-surface.json`. When attaching a coordinate to the map, Atlas excludes the interior of a below-ground passage. A pin on a mapped surface entrance can use the stairs there. Underground passages remain available as intermediate parts of a connected walk. The access file belongs to the same dated extract and edge order as `data/walk.npz`.
