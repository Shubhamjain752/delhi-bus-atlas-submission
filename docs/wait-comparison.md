# Which planner got the passenger there sooner?

This report covers the earlier planner at `eb1c018`. The [new comparison](joint-comparison.md) tests the change proposed below, choosing each bus’s exit while comparing boarding platforms.

We asked Delhi Bus Atlas and Raftaar to plan the same 204 trips. We then followed the buses in the GPS records. Raftaar found more routes and predicted both pickup and arrival more accurately on average. Atlas sometimes gave substantially better advice. Most of the difference in pickup accuracy came from the smaller sample outside the frequent corridors.

[Every forecast and observation](wait-comparison.csv) · [Run Atlas](../README.md#run) · [How Atlas chooses stops](technical-note.md#choosing-between-close-arrivals)

## Atlas and Raftaar on the same searches

| Measure | Atlas | Raftaar |
| --- | ---: | ---: |
| Searches with a bus journey | 187 of 204 | 202 of 204 |
| Average pickup error, 118 comparable searches | 10.99 min | 9.77 min |
| Pickups within ten minutes | 78 of 118 | 86 of 118 |
| Average arrival error, 31 comparable searches | 10.82 min | 7.37 min |
| Arrivals within ten minutes | 21 of 31 | 25 of 31 |

Atlas gave the closer pickup time on 56 searches. Raftaar was closer on 61 and one tied. For the final arrival, Atlas was closer on 12 and Raftaar on 19.

A good prediction and a fast journey are different achievements. On the 31 journeys we could follow for both planners, the Atlas passenger could have finished clearly earlier twice. Raftaar was earlier five times. The remaining 24 time ranges overlap. These are simulations with estimated walks. We cannot say which bus a passenger actually boarded.

| Pickup test | Comparable searches | Atlas average error | Raftaar average error |
| --- | ---: | ---: | ---: |
| 21 October, 8:30–8:41 a.m. | 58 | 8.19 min | 6.11 min |
| 3 December, 6:00–6:11 a.m. | 60 | 13.70 min | 13.30 min |
| Both mornings, frequent corridors | 95 | 9.87 min | 9.59 min |
| Both mornings, other requests | 23 | 15.64 min | 10.49 min |

The last two rows split the same 118 pickups a different way. The December morning is the cleaner date comparison because Raftaar’s published training data may overlap October. Only ten December finishes could be compared. Their average errors were 14.38 minutes for Atlas and 8.05 for Raftaar.

When both planners chose the same platform and listed the same first lines, Atlas had a small advantage. On those 13 pickups Atlas missed by 10.29 minutes and Raftaar by 10.62. On 85 with different line lists at the same platform the errors were 10.05 and 9.42. The largest gap in this breakdown came on the 20 where the planners sent passengers to different platforms. Atlas missed by 15.45 minutes and Raftaar by 10.70. These small groups help locate failures.

### Two choices that made a large difference

* **Shalimar Bagh, 3 December, case 10.** Atlas suggested Richi Rich and listed several usable lines. It expected a pickup at 6:16 a.m. GPS placed a suitable bus there around 6:19. Raftaar chose Ashok Vihar Crossing. Its first matching sighting was about 68 minutes later than predicted. We could only follow the Atlas journey to the end.
* **Kotla Village, 3 December, case 39.** Both chose the same boarding area. Atlas suggested the 359 to Highland Apartments. It expected a pickup around 6:27 a.m. The first 359 we could trace came around 7:20. Raftaar offered several lines to Mayur Vihar Phase III Crossing. Its first matching bus appeared around 6:16. Even with the final walk, its simulated journey finished around 6:45, about 45 minutes ahead of Atlas.

An earlier bus may be missing from the recording in either example. [Raftaar’s route search](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py) combines service frequencies during the search. Atlas checks mapped walks and uses past sightings to compare groups of buses serving the same platforms. This can exclude a useful line if its exit is different or the pedestrian map has a gap. Each planner used its own walking estimates, so the comparison covers the whole recommendation.

## What changed in Atlas

Previously, a boarding stop could disappear while Atlas was still using timetable waits. Atlas now keeps direct boarding and exit pairs through the historical wait calculation and checks additional connections from nearby stops. For each connection it includes the walk and time to change. The transfer search still has limits. In [Sheikh Sarai](nearby-stop-replay.md), the revised search recommends the college and also shows a direct bus whose final walk we could not map. The often quoted eight extra seconds came from comparing two different walking models. On the same Atlas map the difference is 3 minutes 20 seconds.

### Why we kept the original first choice when waits look close

At Karol Bagh, walking one extra second to Jhandewalan gave access to a bus that reached Super Bazar about 42 minutes earlier in our recording. That case prompted a test. Should Atlas automatically favour a nearby route when the predicted finishes are close and a combination of historical waits and arrival times looks better?

We fixed the rule before checking 204 other requests. It changed seven first choices. On the 132 pickups we could compare between the two Atlas versions, one prediction improved, five got worse and 126 tied. Average error rose from 11.08 to 11.43 minutes. The 38 comparable arrival errors were unchanged. Those counts differ from the Raftaar table because the two Atlas versions could be scored together more often.

The current planner keeps the original first choice and can show the alternative beside it. The ledger labels the rejected automatic switch **Wait trial**. The 204 searches informed that decision. They cannot also serve as independent proof of the final policy.

### Can Atlas learn from its own timing errors?

We fitted a simple correction to 104 pickup errors from 21 and 23 October. Moving the pickup estimate 118 seconds later minimised the average absolute error on those observations. We kept that adjustment fixed and checked other trips. The experiment changes only the predicted time for the chosen first bus.

On the 60 comparable December pickups, the adjustment helped 40 and hurt 20. It brought Atlas’s average error down from 13.70 to 12.99 minutes, just below Raftaar’s 13.30. But only 34 adjusted predictions fell within ten minutes, compared with 35 for the original and 37 for Raftaar. We had already seen the December results when we designed this check.

On Promon’s October requests, the same correction improved 192 of 327 measurable Atlas pickups and worsened 135. Average error fell only from 31.53 to 31.20 minutes. The number within ten minutes stayed at 166. These are our predictions on their inputs. We did not use Promon predictions to fit the correction.

The adjustment stays in the evaluation code. A blanket delay could make someone leave too late or miss a change. A useful correction needs to predict when a delay applies and recheck the onward journey. [Recalculate the experiment](../tools/check_pickup_calibration.py)

### When another bus arrives at the same stop

A passenger can now check other buses from the same platform and see where to get off, how to walk from there and how the journey compares. Atlas checks up to two extra exits for a direct recommendation. Each new line must have a mapped final walk and add at most five minutes to both the walk and the combined ride and walk, assuming the same boarding time. For each extra line Atlas shows the latest time to board to match the original estimate. It subtracts the ride and the new walk from the original arrival time. This lets someone at the stop compare buses as they arrive. This leaves the first-choice forecasts above unchanged.

Of 125 direct first choices, 12 offered another exit. We checked the 14 extra groups of lines separately. Eight had a clear pickup in the recording. All eight appeared after the time needed to match the original forecast. The other six pickups were unresolved. We could follow four extra journeys to the end, but only one had a complete original journey to compare with it. The original finished earlier there.

These alternatives can still be useful if the expected bus fails to appear. At Desu Colony, Janakpuri, we could not trace the recommended pickup. An additional line and a walk of about four and a half minutes gave a simulated finish around 6:34 a.m. We cannot tell whether that saved time. This is an exploratory check because we used earlier failures to design the feature. [Every extra exit, boarding target and GPS result](other-exits.csv)

## Atlas on Promon’s published journeys

We ran Atlas on the same 600 October requests, 200 November requests and one published example. We used Promon’s published scores as requested. We did not rebuild their missing trained model. [All 801 Atlas results](promon-december.csv) · [Promon’s published evaluation](https://github.com/aoi01/transport-stack-hackathon-2026/tree/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth)

| Planning ahead, 25–31 October | Atlas | Promon, as reported |
| --- | ---: | ---: |
| Searches with a traceable finish under each team’s rules | 35 of 600 | 406 of 600 |
| Average arrival error on those finishes | 35.75 min | 23.19 min |
| Within ten minutes | 13 of 35 (37.1%) | 43.6% |

Promon reports a smaller error and much more complete evidence. The samples and rules differ. For example, Promon can extend a trace near a terminal. Atlas requires sightings of the same bus at the exit. Atlas returned a plan for 524 of 600 requests. In 229 cases the trace stopped short of confirming a required exit. In 150 there was no qualifying pickup within the observation window on at least one leg. An incomplete trace cannot establish that a bus failed to run. We cannot count head-to-head wins against Promon from these aggregates. Their separate live result was 20.57 minutes on 384 finishes. Atlas received no live feed here.

For 17 November, Atlas returned a route on 184 of 200 requests, including 17 direct journeys. Promon reported 200 of 200 with 71 direct. Median predicted durations were 72.6 and 75.6 minutes respectively, each across the journeys that planner returned. Coverage favours Promon. Actual journey times are unknown. For [their 8:30 a.m. Kashmere Gate to Nehru Place example](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/README.md#api), Atlas predicted 9:39 a.m. and Promon 9:52 a.m. There is no verified arrival for that comparison.

### Did Atlas itself improve on the longer journeys?

Each row keeps only requests with a usable GPS result for both versions, including checks on the time available to change. Errors are in minutes. The [baseline](promon-baseline-journey-times.csv) and [intermediate version](promon-journey-times.csv) are earlier December builds. Neither is the original November submission.

| Earlier version and measure | Matched | Earlier error | Current error | Improved / worse / tied |
| --- | ---: | ---: | ---: | ---: |
| Baseline pickup | 280 | 40.54 | 30.91 | 127 / 68 / 85 |
| Baseline finish | 23 | 25.06 | 27.52 | 5 / 5 / 13 |
| Intermediate pickup | 321 | 30.60 | 31.54 | 60 / 48 / 213 |
| Intermediate finish | 33 | 34.14 | 36.42 | 5 / 6 / 22 |

The largest gain came from earlier changes to boarding advice. Widening the platform search helped some trips but also introduced large misses. Against the intermediate version, more pickup predictions improved than worsened, yet the losses were large enough to raise the average error. Counts compare errors rounded to the nearest second. Each row uses its own matched set.

The next routing change worth testing is to compare all usable lines at a platform **before choosing the exit**. For each bus that might arrive first, price in its own ride, any connection and the final walk. Then compare the resulting finish times across platforms. Today Atlas groups lines that share an exit and shows a limited set of other exits separately. A fair test would freeze that rule and compare on new dates with the same walking assumptions for both planners.

### Reproducing the Promon comparison

The [original replay instructions](promon-journey-times.md) identify the exact inputs, dates and GPS indexes. October boarding history ends on 24 October and November uses the full month. These are retrospective requests on the available pedestrian map. We retained earlier first choices only where the trial could not have promoted another journey. The score uses the first choice, even when another returned option looked faster. To rebuild the public table from the forecast, GPS and deadline files produced by those instructions, use the following command with a new output filename.

```sh
python tools/export_promon_comparison.py --inputs atlas-forecasts.jsonl atlas-outcomes.jsonl atlas-boarding-checks.jsonl --csv rebuilt.csv
```

## What about Google Maps and live GPS?

The [November forecasts and bus sightings](../submission/05-validation.pdf) cover real searches saved before departure. GPS confirmed parts of those journeys. We lack a measured door-to-door comparison with Google Maps.

Neither planner used live positions in the 204-search test. In an [earlier live replay](holdout-fresh-results.md), a position update could change the selected route even when the new first bus had weak evidence. The [earlier study](passenger-replay.md) explains where that helped or hurt. The numbers above describe planning ahead.

## How to check the results

We drew 96 October and 108 December requests with seed 47280651. Two thirds came from frequently scheduled corridors. We excluded origin and destination pairs in the earlier local comparison sets. Both mornings had appeared in previous studies. This sample says little about nights, weekends or the entire city.

For 21 October, Atlas used ride history from 10–13 October and a special boarding archive ending on 18 October. For December it used all of October. The supplied default archive has a later first cutoff, so use the replay command to reproduce the October experiment. The pedestrian map was prepared later. Each planner received the same endpoints and departure. We scored the first bus itinerary it recommended. Two Raftaar walk-only results are excluded from bus coverage.

We looked for the first eligible bus after the estimated walk. A pickup needs an unambiguous arrival at the right platform. We follow the same vehicle to the exit. For a change we carry the time range forward, allow the connecting walk and 90 seconds, and check the next bus. We exclude uncertain boarding order, unresolved branches and connections that fail the recorded boarding deadline check from the affected scores. We add each planner’s final walk. The ledger gives the observation intervals in Delhi time. Error is the prediction minus the interval midpoint. The tables average the absolute errors. Empty cells mean insufficient evidence. Sparse GPS and different walking assumptions can change who appears to win.

From the repository root, the first command checks the paired arithmetic with Python alone. The others need the [planner data and build dependencies](../AGENTS.md).

```sh
python tools/summarize_nearby_replay.py --ledger docs/wait-comparison.csv
python tools/check_pickup_calibration.py
python tools/export_promon_comparison.py
python tools/replay_wait_comparison.py --case 2026-12-03-risk-39
python tools/replay_wait_comparison.py --exits exits.jsonl
```

The last command reproduced all 204 first choices, including platforms, eligible lines, pickups and finishes. It writes the additional exits to a new file. The CSV keeps the original computation timestamps, including unchanged choices. With the dated passage indexes and receipt cutoffs, run `python tools/score_other_exits.py exits.jsonl study/indices checked-exits.csv` to trace the extra lines. Raw vehicle histories are omitted. [Earlier replay protocol and dependencies](passenger-replay.md) · [API fields](api.md) · [Original nearby-stop test](nearby-stop-replay.md)
