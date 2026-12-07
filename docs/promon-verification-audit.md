# Why Promon could score 406 journeys and Atlas could score 38

This page explains the original counts. We also [ran the revised planner on the same 600 requests](promon-recheck.md) and [tested new pairs against Raftaar](december-comparison.md).

The same October archive gives different answers to two questions. Atlas asks whether GPS caught the first eligible bus at both platforms on one uninterrupted track. Promon also estimates when that bus passed stops between sightings. The teams chose different journeys. **Both numbers count simulated finishes.** Neither team observed a passenger boarding, making the connection or completing the walk.

This audit freezes the [Atlas comparison at fa1ae07](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/blob/fa1ae07/docs/promon-joint.csv). It covers the **first** recommendation for each of 600 reconstructed requests on 25–31 October 2026. Promon sampled requests for which it found a plan. Reconstructing that sample assumes the original v32 stop order. [Request reconstruction](promon-journey-times.md) · [Promon's published counts](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth/journey_replay_metrics.json)

## How the counts add up

| First reason a journey could not be scored | Atlas | Promon | Difference |
| --- | ---: | ---: | ---: |
| No plan | 76 | 0 | 76 |
| No qualifying pickup in the allowed time | 146 | 72 | 74 |
| Could not follow a bus to its exit | 231 | 122 | 109 |
| Other Atlas checks stopped the replay | 109 | 0 separately reported | 109 |
| **Total without a finish** | **562** | **194** | **368** |
| **Scored** | **38 (6.3%)** | **406 (67.7%)** | |

The Promon failure counts are the unique integers consistent with its rounded percentages. These differences reconcile the totals. Without paired records they cannot tell us which requests changed categories. Even if all 76 unanswered Atlas requests had a Promon finish, **at least 292** Promon finishes must concern requests where Atlas had a plan but could not follow it to the end.

**Transfers matter.** Atlas recommended just 36 direct trips and completed 11. Of 488 transfers, only 131 had a fully traceable first ride. Just 27 of those also had a traceable second ride. Promon completed 173 direct and 233 transfer journeys. That is 137 more direct *finishes* than Atlas even *offered* as first choices. Promon's results do not give the total number of direct recommendations.

| First stopping point among 524 Atlas plans | First bus | Second bus |
| --- | ---: | ---: |
| No qualifying pickup | 123 | 23 |
| Missing same-track exit | 186 | 45 |
| Uncertain route branch | 44 | 23 |
| First fix already inside the stop area, with no approach | 16 | 8 |
| Pickup time overlaps the passenger's arrival at the stop | 7 | 3 |
| Cannot order the first two buses | 4 | 0 |
| Bus returned to the boarding stop before the exit | 2 | 2 |

A missing pickup can mean a gap in usable GPS. A missing exit can mean a broken track. Neither establishes that the service failed.

## Changing the evidence on the same Atlas plans

We kept the original route choices, allowed lines, platforms, walks, 90-second transfer allowance and four-hour observation limit, capped at midnight. Each row below uses all 600 requests. We never skip an earlier eligible bus just because a later one is easier to follow.

| Evidence accepted | Direct finishes | Transfer finishes | Total |
| --- | ---: | ---: | ---: |
| Published Atlas rules | 11 | 27 | **38** |
| Also resolve an uncertain branch if the same track reaches the exit | 14 | 34 | **48** |
| Use the first in-area fix as a point time and drop the branch, approach, interval-order and return checks | 14 | 42 | **56** |
| Also infer missing exits between consecutive observed stops | 14 | 69 | **83** |
| Also infer pickups between consecutive observed stops | 15 | 80 | **95** |

The last row adds 60 finishes and loses three of the original 38. **51 of the 95** rely on at least one inferred pickup or exit. Average absolute arrival error on these 95 is **42.24 minutes**, compared with **37.16** on the original 38. The predictions never changed. The journeys we could score and some reconstructed arrival times changed.

**Why a finish can disappear.** On 26 October, request 584 allowed five lines from Ayudham Society / Prem Nagar. The D-123DOWN entered the stop area between 12:08:44 and 12:08:55 and was seen at Chhawla Stand Najafgarh by 12:25. Interpolation puts an 818DOWN at the pickup around 11:46:20. That earlier bus now counts as the first, but its track cannot establish an exit. The replay loses the finish.

This experiment fills times in proportion to distance between stops on the representative v32 route, only when the two observed stops occur in forward order and all relevant positions are unique. It keeps the Atlas track breaks. We did not reproduce Promon's full reconstruction or rescore its plans. The 95 is a separate sensitivity check.

## What else differs in Promon's replay

- [Atlas indexing](../tools/index_journey_gps.py) starts from [reports received within 90 seconds](../tools/fleet_gps.py). A fix must be within 45 m and at least 12 m closer to that platform than the next candidate. Conflicting simultaneous fixes, a changed route or trip, a gap over 120 seconds or a jump above 30 m/s can break a track. The [scorer](../tools/score_heldout_journeys.py) requires the same track through each ride.
- [Promon](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/scripts/gps_to_parquet.py) does not apply that receipt-age filter. It chooses [ordered anchors within 60 m](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/passages.py), requires at least five, and [projects fixes onto a representative route](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/passages_v2.py). Its [journey replay](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/validate_journeys.py#L104-L117) can interpolate both stops within the span of a run. It waits up to three hours per boarding after the modeled walk.
- **Joining split trip labels helped.** Promon joins adjacent trips on the same vehicle, day and route when stop order advances or holds and elapsed time fits its expected ride plus 15 minutes. In an [earlier fixed-plan experiment](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/docs/phase1_prototype.md#L777-L787), this raised coverage from 343 to 387.
- **Terminal reconstruction explains only a small share.** [Promon extends a trace](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/passages_term.py) when at most 5 km remain and the same vehicle and route come within 200 m of the terminal inside 30 minutes, before the next recorded trip. Its [final experiment](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/docs/phase1_prototype.md#L902-L909) went from 379 to 406, a net 27. The two experiments used different versions, so adding 44 and 27 would misstate their joint effect.

Promon's broader coverage is useful. Atlas also has a real coverage problem, especially on transfers. The missing [individual Promon plans and outcomes](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/.gitignore) prevent an exact split between route choice and reconstruction. Comparing the two reported errors as if they covered the same rides would be misleading.

## Repeat the checks

Run the [audit](../tools/promon_verification_audit.py) without arguments for counts from the public CSV. To reproduce the fixed-plan tests, generate the forecast ledger and GPS outcomes at Atlas commit `fa1ae07` using the [October instructions](promon-journey-times.md) and [daily index build](passenger-replay.md). Then use this audit script with those files. Keep the intermediate observations private.

```sh
python tools/promon_verification_audit.py
python tools/promon_verification_audit.py --forecasts atlas-forecasts.jsonl --outcomes atlas-outcomes.jsonl --passages study/passages
```
