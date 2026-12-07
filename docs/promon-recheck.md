# What the revised Atlas did on the 600 October requests

We went back to the [same reconstructed requests](promon-joint.csv) behind the 38 versus 406 comparison. We saved the revised planner’s first choice for every request and followed its buses using the **same Atlas GPS rules** that produced 38. We kept the original time, coordinates and four-hour observation limit. A walk still takes its predicted time. This is a repeat test on familiar requests. [Separate test on 192 new pairs](december-comparison.md)

| First choice | Earlier plans | Earlier finishes | Revised plans | Revised finishes |
| --- | ---: | ---: | ---: | ---: |
| One bus | 36 | 11 | 36 | 11 |
| Two buses | 488 | 27 | 304 | 26 |
| Three buses | 0 | 0 | 189 | 4 |
| Four buses | 0 | 0 | 59 | 0 |
| Total | 524 | 38 | 588 | 41 |

A plan tells someone how to travel. A simulated finish means we could also follow each bus they would have taken. More changes mean more chances for a missed bus or a break in its GPS track. A failed check does not prove that the bus never ran.

## Did Atlas predict arrival more accurately?

We could compare both versions on 34 requests. The average difference between predicted arrival and the simulated finish was 37.80 minutes before and 39.10 minutes now. The revised prediction was closer on 1, farther off on 3 and tied on 30. These comparisons measure timing accuracy. A more accurate forecast can still describe a slower journey.

These are the largest changes in each direction. The request number links the [earlier](promon-joint.csv) and [revised](promon-recheck.csv) results.

| Request | Revised buses | Earlier error | Revised error |
| --- | --- | ---: | ---: |
| 39 | 253DOWN → 939UP | 39.8 min | 39.6 min |
| 300 | 73DOWN → 966DOWN → 405UP | 1.4 min | 29.2 min |

Across each version’s own traceable journeys the errors were 37.16 minutes on 38 and 44.22 minutes on 41. Only 34 overlap. Requiring evidence that the passenger could also meet every printed boarding deadline leaves 41 revised finishes. The main comparison keeps the original scoring rule for consistency.

## Would the passenger have arrived sooner?

On 31 of the 34 comparable requests the simulated arrival ranges overlap. The revised choice finished earlier once and later twice. We assumed the passenger could board the first eligible bus we could identify and walk at the planned pace.

* **A change that cost time.** On 29 October, request 300 started at Upper Ridge Road. Both versions took the 73 to Super Bazar. The earlier version then took the 460 towards Sarita Vihar. The revision suggested the 966 and another change at the Zoo for the 405. It predicted an 11-minute saving. Following the recorded buses put the three-bus option at the destination around 10:57 a.m., about 17 minutes after the simpler trip. Neither involved walking.
* **An earlier arrival with a larger prediction error.** On 31 October, request 599 switched to the 234 and 333 towards BBM Depot. It would have finished about three minutes sooner, even though the arrival estimate was farther off.

The larger search kept all 524 previously answered requests and found 64 more. The timing results give us a reason to show simpler alternatives prominently and to test the risk of a missed change on another set of trips.

## Where the revised replay stopped

| First outcome | Requests |
| --- | ---: |
| Could not follow the bus to the exit | 255 |
| No qualifying pickup before the observation window closed | 173 |
| The GPS route could have taken a different branch | 67 |
| Could follow each bus through its exit | 41 |
| The first sighting was already at the stop | 30 |
| No complete bus plan | 12 |
| The passenger and bus may have reached the stop in either order | 10 |
| Could not tell which bus came first | 8 |
| The bus returned to the pickup before the exit | 4 |

## Why Promon reports 406

Promon chose requests its planner could serve. It recommended different journeys and reconstructed more missing bus passages. Promon’s 406 is its published simulation total. We do not have its individual scored trips or a matching trained model. The [audit](promon-verification-audit.md) separates what we could reproduce from what remains unknown. On the revised Atlas plans, [relaxing timing checks and estimating missing passages](inferred-finishes.md) gave 95 finishes. Of these, 50 needed at least one estimated stop time. Promon also joins some split GPS tracks and estimates some terminal arrivals. The counts cannot establish which planner predicted arrival more accurately.

## Repeat this comparison

With just the public tables, run `python tools/verify_promon_recheck.py` to check the time ranges, error calculations and counts.

To rerun the simulation, use the [frozen planner](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/83d44fd0f742d673357b8415928b4bf2f126b8a0) in `../frozen-atlas` and the [daily passage indexes](passenger-replay.md). Run the commands below from the latest checkout. The saved forecast file for this run had SHA-256 `a68bd7443a1990d75ebf8adddf921196299d7786f0aa148b28741e27bd0be8e2`. The public table omits vehicle identities. Only the request columns of the older table enter the forecast. The second command opens the GPS indexes after all 600 predictions have been saved. The [new results](promon-recheck.csv) include one row per request. Signed errors in seconds are predicted time minus the midpoint of the simulated arrival range. Blank errors mean insufficient evidence. The pickup columns include the displayed deadline check. The simulated finish interval uses the original rule. The two deadline columns show what survives when we enforce the latest boarding times as well.

```sh
python tools/recheck_promon_requests.py forecast forecasts.jsonl --atlas ../frozen-atlas
python tools/recheck_promon_requests.py score forecasts.jsonl --passages study/passages --csv recheck.csv
```
