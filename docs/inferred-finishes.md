# How many journeys can we follow if GPS misses a stop?

Imagine that a bus reports its position at the stop before yours and again at the next stop. We can estimate when it passed your stop from the distance between them. We still do not know whether it stopped or whether you boarded. That difference matters when we count how many journeys GPS can help us check.

We kept the planners’ original choices. Only the way we read the later GPS records changed. All walks use the planner’s estimate.

## The new October trips

These are the 168 October searches from the [192 new pairs](december-comparison.md). We left the 24 December searches out of this experiment because the morning recording ends early. Each cell counts simulated finishes. The number in parentheses counts those that depend on at least one estimated stop passage.

| Planner | Original rules | First sighting | Also infer exits | Also infer pickups |
| --- | ---: | ---: | ---: | ---: |
| Revised Atlas | 23 | 32 | 41 (11) | 46 (20) |
| Earlier Atlas | 23 | 32 | 41 (11) | 44 (18) |
| Raftaar | 30 | 39 | 48 (9) | 48 (17) |
| Atlas allowing estimated walks | 24 | 32 | 43 (13) | 47 (21) |

For the revised Atlas recommendations with two or three changes, the original rules supported zero finishes. Allowing all the estimates above gives two. Both need two changes and both depend on an inferred stop time. Neither rule could follow any of the four-bus recommendations to the end. [Outcomes by request](december-inferred.csv)

## Which planner predicted the finish more closely?

Only searches with a finish for both planners under the same rule enter each row. The errors are average minutes early or late, counting both as positive. Different rows can include different trips. A higher count alone tells us nothing about forecast quality.

| Evidence used | Paired trips | Atlas error | Raftaar error | Closer, Atlas / Raftaar / tie |
| --- | ---: | ---: | ---: | ---: |
| Use the first sighting at a stop | 22 | 11.82 | 6.97 | 3 / 19 / 0 |
| Also estimate missing exits | 31 | 16.73 | 12.02 | 7 / 24 / 0 |
| Also estimate missing pickups | 32 | 16.70 | 6.84 | 9 / 23 / 0 |

## The separate 600 requests used to investigate Promon

The [repeat on familiar requests](promon-recheck.md) uses the revised Atlas planner. Its original column keeps the earlier Atlas rule that gave 38 finishes on the old recommendations. The new-pair study above also enforces the boarding deadlines shown to the passenger. Compare counts within each table.

| Planner | Original rules | First sighting | Also infer exits | Also infer pickups |
| --- | ---: | ---: | ---: | ---: |
| Earlier Atlas | 38 | 56 | 83 (27) | 95 (51) |
| Revised Atlas | 41 | 56 | 74 (18) | 95 (50) |

[Revised outcomes](promon-inferred.csv) · [How Promon reached 406 and what we could reproduce](promon-verification-audit.md)

## What each rule changes

1. The original Atlas checks allow uncertainty around the time a bus reaches a platform. If the passenger may have missed it, or we cannot tell which service came first, the replay can stop.
2. First sighting uses the first GPS point inside the stop area as a single time. It drops the approach, branch, ordering, return and displayed deadline checks. This can make an uncertain connection look feasible.
3. The next column estimates a missing exit between consecutive sightings at other stops on the same vehicle track. We divide the elapsed time in proportion to distance along the ordered stops. Repeated stops and backward movements cannot supply that estimate.
4. The final column does the same for pickups. A newly identified earlier bus can displace a later one we could follow. That is why a count can stay flat or fall even as new trips become measurable.

We keep the first eligible bus, the walking time at each change and 90 seconds to board. We stop after four hours or at the end of the recorded day. We keep breaks in the track and never extend it beyond its last sighting. Promon also reconstructs some split runs and terminal arrivals. These columns cannot reproduce its score.

## Repeat the experiment

Build the [October passage indexes](passenger-replay.md) and the [600 saved forecasts](promon-recheck.md). Run these commands from the project root with unused output names. The CSV records the outcome and whether a stop time was inferred. Signed error is predicted arrival minus simulated arrival in seconds.

```sh
python tools/check_inferred_finishes.py study/passages new-pairs.csv
python tools/check_inferred_finishes.py study/passages repeated.csv --ledger forecasts.jsonl
```
