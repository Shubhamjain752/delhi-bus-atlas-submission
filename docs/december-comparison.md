# Atlas found 16 more routes. How many could we follow?

On 192 new pairs of places, Atlas kept all 145 searches the previous version could answer and found **16 more**, for **161 bus plans**. Raftaar returned **190**. Allowing Atlas to estimate missing walks raised its total to **163**.

We saved each planner’s first recommendation before checking the recorded buses. Neither planner saw live updates in this test. Some dates had appeared in earlier work. A “finish” below means we could follow the buses and add the estimated walks. Nobody rode these trips for the test.

The clearest gain was on longer trips. Atlas covered 44 of 64, up from 35. GPS supported the first pickup on 10 of the 16 newly covered searches across all distances. We could follow none of those 16 to the destination. On requests both planners could score, Raftaar usually predicted pickup and arrival more closely than revised Atlas.

[Registered protocol](december-protocol.md) · [All requests](december-requests.csv) · [Every result](december-cases.csv) · [Summary tables](december-summary.csv) · [Reproduce the comparison](december-reproduction.md)

## Coverage on the same 192 requests

The change counts show how many recommendations need zero, one, two or three bus changes. A supported finish means that GPS follows each required bus to its advertised exit under the planner's walking assumptions.

| Planner | Bus plans | Changes, 0 / 1 / 2 / 3 | Supported pickups | Supported simulated finishes |
| --- | ---: | ---: | ---: | ---: |
| Revised Atlas | 161 | 54 / 70 / 28 / 9 | 104 | 23 |
| Previous Atlas | 145 | 53 / 92 / 0 / 0 | 93 | 23 |
| Raftaar | 190 | 73 / 45 / 72 / 0 | 130 | 30 |
| Atlas with estimates allowed | 163 | 54 / 71 / 29 / 9 | 108 | 24 |

| Compared with | Both returned a plan | Revised Atlas alone | Other planner alone | Neither |
| --- | ---: | ---: | ---: | ---: |
| Previous Atlas | 145 | 16 | 0 | 31 |
| Raftaar | 160 | 1 | 30 | 1 |

Of the 16 extra plans, nine need two changes and four need three. The other three fit the earlier limit of one change. On the 30 requests covered only by Raftaar in the second comparison, GPS supported 17 first pickups. None could be followed to the end.

**One new route illustrates the limit of the evidence.** On 26 October at 5:46 p.m., Atlas suggested walking 666 m to ISBT Kashmere Gate on Lothian Road, changing at Jama Masjid for the 347UP and walking another 898 m after getting off at Mayur Palace. It predicted a first pickup at 6:00:30. GPS placed a suitable 405UP at Kashmere Gate between 5:59:02 and 5:59:24. We could not follow that bus to Jama Masjid. The first prediction was close, but we cannot tell whether the connection worked.

### Walking assumptions

| Planner | No walk time | Mapped | Mapped with caution | Includes a distance estimate |
| --- | ---: | ---: | ---: | ---: |
| Revised Atlas | 50 | 21 | 90 | 0 |
| Previous Atlas | 50 | 20 | 75 | 0 |
| Raftaar | 0 | 0 | 0 | 190 |
| Atlas with estimates allowed | 50 | 20 | 81 | 12 |

A caution means the walking search connected a pin to a different nearby path, inferred an approach to a crossing or used a road without a mapped sidewalk. We flag the whole recommendation if any included exit has that uncertainty. Raftaar uses distance-based walking estimates.

When estimates were allowed, **12 Atlas recommendations included an unverified walk**. Ten were requests where the default already had an option. Of the two additional plans, GPS supported one first pickup and neither finish. GPS cannot verify a footpath, a safe crossing, the rider's pace or whether they boarded.

### What happens when Atlas cannot give complete directions?

We checked the [31 remaining searches](december-incomplete.csv) again on the map using the default walking setting. In ten, Atlas can get the passenger to a nearby stop but cannot map the last walk. In twelve, it can suggest buses if the passenger can arrange both outside walks. In nine it has no bus suggestion. None of these 31 counts as a complete plan. Run `python tools/check_incomplete_trips.py check.csv` to repeat this follow-up.

## Accuracy where both first choices could be checked

Each row includes only requests that could be scored for both planners in that row. Error is measured in minutes against the midpoint of the supported time range. Lower is better. The first number in each pair is revised Atlas.

| Comparison | Pairs | Mean absolute error | Median absolute error | Closer, revised / other / tied |
| --- | ---: | ---: | ---: | ---: |
| Pickup vs previous Atlas | 89 | 20.93 / 21.11 | 6.49 / 6.56 | 5 / 3 / 81 |
| Finish vs previous Atlas | 22 | 11.48 / 11.48 | 8.13 / 8.13 | 0 / 0 / 22 |
| Pickup vs Raftaar | 86 | 19.60 / 15.62 | 7.13 / 6.39 | 33 / 53 / 0 |
| Finish vs Raftaar | 15 | 13.19 / 10.57 | 9.21 / 5.79 | 3 / 12 / 0 |

Most of the pickup error gap came from 37 searches where the planners chose different stops. In 16 of those, Atlas could map a walk to Raftaar’s stop in time for the observed pickup. That leaves room to improve which services we recommend even with the current walking map. [Three examples and the full breakdown](december-pickups.md)

### Which advice led to an earlier simulated finish?

Both Atlas versions produced identical arrival forecasts and simulated finish ranges on all 22 comparable requests. Nineteen involved a direct ride.

Against Raftaar, 14 of 15 finish ranges overlapped. On 14 of the 15 requests both planners recommended direct rides. At the interval midpoints Raftaar finished about 22 seconds earlier on average.

**The only clear time difference came from a walking assumption.** On 31 October at 7:41 p.m., both planners led to the same recorded 919DOWN from Rohini Sector 21 to Prehladpur Crossing. Atlas mapped a 595 m final walk taking 7 minutes 56 seconds. Raftaar estimated 193 m and 2 minutes 42 seconds. That accounts for the entire 5 minute 14 second gap on this trip. We have no timed walk to settle it.

These results show no reliable travel-time advantage for either planner. The sample is small, the walks are modelled and untracked buses may have passed first.

## How much evidence survived each change?

| Changes on revised Atlas | Plans | Supported pickups | Supported finishes |
| ---: | ---: | ---: | ---: |
| 0 | 54 | 39 | 20 |
| 1 | 70 | 41 | 3 |
| 2 | 28 | 19 | 0 |
| 3 | 9 | 5 | 0 |

On 64 revised Atlas plans, the main obstacle was a missing GPS observation of the same vehicle at the intended exit. None of the 37 recommendations with two or three changes could be followed all the way through.

We also tested what happens if we estimate missing stop times between GPS sightings. The [separate results](inferred-finishes.md) show how much that changes the comparison. We kept the original rules for all the tables here.

We use only the first ordinary recommendation and the lines and exits included in it. An uncertain first bus ends the trace. At each change we use its own walk and 90 seconds, and check any line-specific boarding deadline. A later failure leaves an already supported first pickup intact. We never skip the first bus to score a later one.

## Who and when this covers

We drew 64 trips along busy lines, 64 across the city and 64 longer trips whose reference platforms share no scheduled pattern. None repeats an earlier pair in the exclusion set, including reversed pairs or pairs with both ends within 200 metres. We used 25–31 October and the recorded morning of 3 December 2026. Each planner used its own history with no live updates. Raftaar's packaged model may include the October dates. December falls outside both October histories, but recording ended at 07:34:39, so longer rides could run out of evidence.

Rows overlap. Plan counts follow revised Atlas / previous Atlas / Raftaar / Atlas with estimates allowed. Matched counts compare revised Atlas with Raftaar.

| Group | Requests | Bus plans | Matched pickups | Matched finishes |
| --- | ---: | ---: | ---: | ---: |
| Busy, 2–7 km | 64 | 64 / 63 / 63 / 64 | 37 | 13 |
| City, 4–12 km | 64 | 53 / 47 / 63 / 53 | 24 | 2 |
| Long, 13–28 km | 64 | 44 / 35 / 64 / 46 | 25 | 0 |
| Weekday peak | 60 | 51 / 46 / 59 / 52 | 31 | 7 |
| Midday | 28 | 24 / 22 / 28 / 25 | 11 | 2 |
| Weekend | 48 | 42 / 39 / 47 / 42 | 23 | 5 |
| After midnight | 28 | 17 / 13 / 27 / 17 | 5 | 0 |
| 3 December | 24 | 21 / 19 / 24 / 21 | 13 | 0 |

December is the cleaner comparison by date. On 13 matched pickups, revised Atlas had a lower mean absolute error, 12.52 minutes against 17.21, though Raftaar was closer on seven individual requests. No December finish could be scored for any planner. These deliberately mixed cases cannot establish population coverage or the reliability of a particular transfer in person.

## Why Promon reported 406 simulated finishes

Promon used a separate set of 600 October requests and filled more gaps in bus tracks. We [reconstructed its requests](promon-recheck.md), counted where Atlas lost the trail and [tested how the evidence rules change the total](inferred-finishes.md). We cannot compare the two planners’ errors on the same individual journeys from the published results.

## Separate diagnostic on the earlier 21 misses

The [previous comparison](joint-comparison.md) identified 21 requests where only Raftaar returned a route. We knew these cases during development and excluded all 21 from the fresh score.

| Planner | Plans out of 21 | Changes, 0 / 1 / 2 / 3 | Supported pickups | Supported finishes |
| --- | ---: | ---: | ---: | ---: |
| Revised Atlas | 4 | 0 / 3 / 1 / 0 | 2 | 0 |
| Previous Atlas | 0 | 0 / 0 / 0 / 0 | 0 | 0 |
| Raftaar | 21 | 5 / 10 / 6 / 0 | 12 | 2 |
| Atlas with estimates allowed | 10 | 0 / 8 / 2 / 0 | 7 | 1 |

The revised default recovered 4. Allowing estimated walks added 6 and still left 11 without a complete first bus plan. Partial directions are outside these counts. The [separate walking investigation](known-walks.md) explains which gaps remained and how the planner can still show a bus between nearby stops.

The [case table](december-cases.csv) marks these rows `diagnostic`. Its frozen instructions, stop-entry intervals, uncertainty flags and failure reasons let readers check each count without vehicle identifiers. See the [input fingerprints](december-inputs.json) and [verification instructions](december-reproduction.md).
