# Would adding divided roads recover the missing walks?

Allowing walks along more divided roads gave us a street-based estimate for just **one of 23 missing walks**. That walk, from Khyber Pass, already had a distance estimate. The experiment added no complete journey among the 15 original platform choices. We kept these experimental roads out of the planner.

## What the map showed

We counted a walk when at least one metre of its returned path, rounded to whole metres, followed one of the added roads.

| What the search assumes at junctions | Missing walks that used an added road |
| --- | ---: |
| Keep opposite sides of major roads separate unless a crossing is marked | 1 of 23 |
| Also keep the sides of local motor streets separate | 1 of 23 |
| Ignore which side of the road the passenger needs | 9 of 23 |

At Khyber Pass, the test traced 301 m. About 178 m followed [Sham Nath Marg](https://www.openstreetmap.org/way/1413413915), a two-lane, one-way road with no sidewalk information on that way. The line then followed a [residential street](https://www.openstreetmap.org/way/1124093717). The final 51 m to the pin was inferred. Keeping the sides of local streets separate too produced 516 m. Neither length has been checked on foot.

The result changes sharply when a search treats a road centreline as reachable from either side. At Ram Prastha Crossing, for example, the two pins project onto opposite sides of [the same road](https://www.openstreetmap.org/way/1121972541). Joining them along its centreline gives 87 m. That calculation supplies no evidence of a crossing.

## How we checked

We kept Raftaar’s original platforms fixed. The [case list](walking-surface-cases.csv) covers the 23 missing legs and three transfers that exceeded the original 220 m limit. We tested up to 1,600 m at either end and 400 m at a change. This is a check of the walking assumptions on cases we had already examined. We did not rescore buses, test new dates or observe pedestrians.

The diagnostic starts with local surface streets and paths. It adds at-grade one-way primary and secondary roads with unknown pavement access. It excludes motorways, trunk roads, flyovers, tunnels and explicit walking restrictions. It uses shared OpenStreetMap nodes and checks inferred approaches of up to 65 m against mapped obstacles. In the main test a pin within one metre of a major road line has an ambiguous side, so we withhold the estimate. A change of side at a junction requires a mapped crossing with markings or pedestrian signals at a simple shared node. A mapped road still cannot establish a continuous pavement.

The [per-leg results](walking-surface-results.csv) give total metres and metres along the additional roads for the shortest path this diagnostic found. A blank means the search found no eligible path within its limits. A zero in the uncertain-distance column means less than half a metre of additional road. The final two columns deliberately ignore road sides. Those lengths are unsuitable for directions. This separate street model omits parts of the main walking graph, so an existing Atlas path can be shorter.

## Repeat the check

Use the project’s build dependencies and the [same Northern Zone extract](https://download.geofabrik.de/asia/india/northern-zone/northern-zone-261101.osm.pbf) as the [walking graph](walking.md). Run from the repository root. The first run builds a local street lookup and checks its original edges and walking directions against the supplied graph. Reuse that lookup on later runs. The diagnostic only needs the public case table, schedule and map assets.

```sh
python tools/check_joint_walks.py --nearest-only
python tools/audit_surface_streets.py --pbf northern-zone-261101.osm.pbf --cache .runtime-street-audit --output .runtime-street-results.csv
python -m unittest discover -s tools/surface_streets -t tools -p test_audit.py -v
```

Map data © OpenStreetMap contributors. Geofabrik supplied the 1 November 2026 extract. The derived street data follows the [Open Database License 1.0](https://www.openstreetmap.org/copyright).
