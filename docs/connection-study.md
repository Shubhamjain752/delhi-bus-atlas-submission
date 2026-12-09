# Can a passenger reach the next bus?

This report describes the 8 December version. The [follow-up study](transfer-risk.md) revisits the four late changes below and tests the new ranking on separate journeys.

Atlas now estimates the walk when a street is missing from the map. It also checks whether the usual pickup time leaves enough time to change buses. We found more journeys and could warn passengers about risky changes. The GPS evidence so far does **not** show that fewer connections were missed.

## How the latest version compared on 112 new journeys

We gave all three planners the same [112 requests](connection-follow-up.csv). The table shows how many journeys each found and how far its predictions were from the recorded bus times. Smaller errors are better. We used exactly the same 38 searches for the pickup comparison and the same six for the arrival comparison.

| Planner | Bus plans out of 112 | Pickups traced | Finishes traced | Average pickup error on 38 | Average arrival error on 6 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Atlas | 108 | 64 | 15 | 17.1 min | 6.0 min |
| Raftaar | 106 | 74 | 12 | 20.9 min | 6.1 min |
| Promon reconstruction | 112 | 68 | 13 | 21.9 min | 12.6 min |

Atlas had the lowest average pickup error in this sample. Its median error was 5.2 minutes, so half the predictions were within about five minutes. A few large misses still matter. Before 4 a.m. only one pickup could be checked for all three planners. Atlas missed that pickup by 87 minutes. On the seven shared November and December pickups, Raftaar averaged 16.1 minutes, Atlas 16.5 and reconstructed Promon 24.7.

We can compare more cases two planners at a time. Against Raftaar, Atlas was closer on 27 of 47 pickups, further away on 19 and tied on one. Against reconstructed Promon, Atlas was closer on 30 of 46. For simulated arrivals, Atlas and Raftaar split eight comparisons evenly. Atlas was closer than reconstructed Promon on five of seven. These samples are too small to rank the planners across Delhi. We did not have Promon’s original fitted model.

### What the final change achieved

We saved the options for these 112 requests and tested a new way to choose which one appears first. The order changed on three searches. For two, the new pickup could not be verified. On the third, the first bus stayed the same. All 64 pickups we could compare before and after had the same error. The lead over the other planners on this sample therefore cannot be credited to the last change.

Of 77 first choices that needed a change, GPS put the simulated passenger in time for the first scheduled connection on 22 and too late on four. One was too close to call. We lacked enough evidence for the other 50. These counts were unchanged by the final ordering. The next priority is to measure the chance of making each change when both buses run early or late, especially after midnight.

[Inspect the first 288 searches](connection-results.csv) · [Inspect the next 112](connection-follow-up-results.csv) · [Open Atlas](https://iitboys-delhi-bus-atlas.vercel.app/)

## The first test exposed a problem with the recommendation

On 288 searches, automatic walks and replacement connections produced 45 more bus journeys. We kept a bus option on every search where the earlier planner had one. But we sometimes put the wrong bus first. On 145 searches with pickup evidence for both versions, the average error increased from 16.6 to 18.2 minutes.

| First choice on the same 288 searches | Bus plans | Pickups we could check | Trips we could follow to the end |
| --- | ---: | ---: | ---: |
| Previous Atlas | 233 | 165 | 29 |
| [Atlas with automatic walks and replacement connections](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/3f6bbd015211476e297af48efd75e9ba0f4d94e8) | 278 | 184 | 30 |
| Raftaar | 273 | 195 | 36 |
| Reconstructed Promon | 287 | 174 | 31 |

Of the 278 first choices, 65 relied on at least one estimated walk. Atlas flagged a possible barrier on 53 of those. The search also took longer. On 132 matching public requests, the median response rose from 2.0 to 5.8 seconds. Network conditions and server load varied.

On 115 pickups we could check for all three competing planners, the average errors were 16.1 minutes for Atlas, 19.7 for Raftaar and 15.0 for reconstructed Promon. One overnight Raftaar prediction missed by over 14 hours. Its median error was 4.8 minutes, against 5.2 for Atlas and 8.2 for reconstructed Promon. Only 15 complete journeys were traceable for all three.

That single overnight error changes the conclusion. Across all 148 shared Atlas and Raftaar pickups, Atlas averaged 17.1 minutes and Raftaar 17.8. Setting that one case aside as a sensitivity check, Raftaar averaged 12.0 minutes and Atlas 16.9. The published scores include it.

### Did passengers have more time to change?

On 29 original first choices, Atlas’s own usual pickup time would have put the passenger at the next stop too late. After the change, 19 first choices no longer had that conflict. Atlas kept six earlier choices with backups and warned about four for which it found no replacement.

The GPS check gives a more cautious answer. On 37 trips we could judge the first change against the advertised time for both versions. Both were in time on 23 and late on 13. One changed from in time to late. That gives us no evidence of fewer missed changes in the first recommendations.

Some backups still helped. On 27 October, a traveller leaving Lady Shri Ram College at 4:53 p.m. would have reached the change about four minutes after the onward bus was due, allowing for the walk and boarding time. The backup left enough time for its first change. We could not establish the final arrival. [Search for change-188 in the results](connection-results.csv).

### Why we changed the order again

At Burari on 28 October, the timetable put the 185DOWN at the stop at about 2:59 p.m. The same planner showed that GPS usually first saw it around 7:03 p.m. We had shown the discrepancy to the passenger without using it in the final comparison.

Recommended now checks the cost of that wait on each shortlisted journey. When there is a backup, Atlas also considers how late that option arrives. It can move another journey ahead and explains the decision. It preserves the original departures so the passenger can still inspect the earlier option.

At Burari the new recommendation was to take the ML06UP or 162DOWN. Atlas estimated pickup at 3:01:30 p.m. GPS put a matching bus at the stop between 3:01:01 and 3:01:12. We could not follow the bus to its exit. This case helped us design the change. We set it aside and used another 112 journeys to test the new order. [Three examples we investigated](connection-diagnosis.csv)

## How the planner handles a gap in the walking map

Someone leaving at 8 a.m. should not have to guess when to start a second search from a nearby bus stop. Atlas first looks for a walking route along mapped streets and crossings. If the map has a gap and the stop is 300 metres away in a straight line, it allows 390 metres on foot. At 4.5 km/h, that puts the passenger at the stop at about 8:05 a.m. Atlas uses that time when choosing a bus.

The same calculation applies between buses and after the last ride. Atlas labels the estimate and leaves that part of the map blank. A fence or divided road could make the walk much longer or impossible. A suspected barrier lowers the route’s priority. A known long detour still counts at its mapped length. You can switch off estimates or set a shorter walking limit.

We revisited [16 stops that previously had no walking time](connection-walks.csv). Atlas now gives a time for all 16 and flags possible barriers at all 16. We also compared the formula with 12,782 short walks for which we have directions. It came within one minute of the map on 74% and underestimated 562 walks by more than two minutes. Missing paths may be harder than this sample. [Walking checks](walking.md)

## How Atlas deals with a risky change

Suppose you need ten minutes on your first bus and three minutes to walk between stops. Atlas also allows 90 seconds to change. To catch an 8:30 bus, you need to board the first bus by 8:15:30. If past journeys suggest you will board later, Atlas looks for another way to finish the trip.

It can find a later service, change the next line, use another exit or avoid the change entirely. It checks the remaining connections in order. A recent, reliable update for the particular bus takes precedence over historical waiting times.

* If the earlier connection still looked possible on at least half the comparable dates, with evidence on at least three dates, Atlas keeps it and shows a backup when available.
* Otherwise, it offers the revised journey and lets the passenger inspect the earlier option.
* If it finds no replacement within the search limits, it warns that the arrival depends on the earlier connection. Sparse GPS records can leave a change unchecked.

Once at the change stop, a passenger who has missed the bus can tap **Missed this bus? Find another**. Atlas keeps the destination and searches from that platform. It does not track the passenger in the background.

[Connection search](../transit/connections.py) · [API fields](api.md#when-the-next-bus-looks-hard-to-catch) · [Tests including a second change and midnight](../tests/test_replan.py)

## Did the earlier failures go away?

We separately revisited the [previous set of 108 searches](first-bus-follow-up.csv). On 18, Atlas’s usual pickup would have been too late for its own first change. Five now lead with a direct bus. Ten offer a different journey involving a change. On the remaining three, Atlas keeps the earlier option and offers a backup. Some revised trips still lack enough history to check every change.

These are changes to the advice. GPS could check both pickup estimates on just seven of the 18. The average error fell from 17.0 to 14.5 minutes. Three improved, one got worse and three stayed the same. There was no trip with a traceable finish for both versions. On request `clock-058`, the revised plan left enough time for the first change but GPS puts the passenger too late for the second scheduled departure.

We also revisited Hanuman Mandir in Rohini, a separate large error from that study. At 12:15 p.m. on 30 October, both versions chose the same first stop. The new plan offered a different set of buses. It allowed 14 minutes until pickup, and GPS showed a matching service after about 17 minutes. The previous plan allowed about 37 minutes, and its first matching sighting came after 115 minutes. Neither bus could be traced to its intended exit. [All 19 repeat checks](connection-rechecks.csv)

## How we ran the tests

We chose [288 new pairs of places and departure times](connection-requests.csv) before checking outcomes. The places are test coordinates near Delhi stops. These are new journeys on dates we have studied before. They do not represent a survey of Delhi passengers.

After inspecting the first results, we fixed the order and reserved another 112 pairs on the same dates. They include 84 October searches, 14 of them before 4 a.m., and 28 later searches. For this test we applied the final ordering function to the exact options saved from the preceding version. This isolates the decision about which option to show first. We kept the original scores separate.

The first 288 searches broke down as follows.

* **25–31 October** supplied 224 searches, including 42 before 4 a.m. Atlas used pickup history through 24 October. Its historical October ride estimates used 10–11 October for weekends and 12–13 October for weekdays. The published Raftaar data overlaps the October test period.
* **22–24 November and 3 December** supplied another 64 searches. Atlas could use all of October. Recordings cover parts of these four days. Late buses can fall outside them.

We saved each planner’s first bus choice without a live feed. We compared the [previous Atlas](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/ce9b33a), the revised planner, [Raftaar’s public planner](https://github.com/gyanps/raftaar/tree/73ea13145f8aedebbfc03eed481d465eaa2b0c43) with its published data, and [Promon’s public planner](https://github.com/aoi01/transport-stack-hackathon-2026/tree/7bf81e2515930de00d97e2205192be6000e0c038) with reconstructed data. Promon’s original trained model was unavailable. We used its simpler ride estimator, reconstructed history through 24 October, historical journey replay and fastest setting. All Promon figures here refer to that reconstruction.

Atlas used the public map’s recommended order, up to three changes, a 1,600 metre limit at each end and 400 metres per change. We kept each planner’s own route choices and walking assumptions. This tests the advice a passenger would see. An isolated test of the waiting model would have to give each planner the same platform and eligible buses.

### What GPS can establish

For each plan we allow the first walk, then look for the first eligible bus we can identify at that platform. GPS gives a time interval. We use its midpoint and count the size of the error whether the prediction was early or late. We leave uncertain pickups blank. A gap in the recording can hide an earlier bus.

To simulate arrival we must also trace the same vehicle to the exit of each ride. At a change we add the walk and 90 seconds, then look for the next suitable bus. We stop after four hours or when the recording ends. We include the final walk. Nobody timed the walks or confirmed boarding. A complete trace is still a simulation.

We separately check whether the passenger could reach a change by the time printed in Atlas. If both ends of the GPS interval put the passenger there too late, we mark the deadline as missed. A delayed onward bus could still be caught. If the interval straddles the deadline, we leave the result uncertain.

### Inspect or repeat the test

Both results files include every request, even when a planner found no bus. Use just `old`, `new`, `raftaar` and `promon` in the planner column for the four first choices. In the first test, old and new refer to the versions before and after automatic walking estimates. In the follow-up they refer to the order before and after the final pickup check. Other rows preserve affected alternatives for inspection. Times ending in `_s` are seconds. The usual pickup measure uses the itinerary time if there is no separate historical estimate. The main comparison always uses the pickup in the itinerary.

With the [project dependencies](../README.md#run) installed, these commands reproduce the comparisons and build an interactive report you can open locally.

```sh
python -m tools.connection_study summary docs/connection-results.csv
python -m tools.connection_study summary docs/connection-follow-up-results.csv --follow-up
python -m tools.connection_report comparison.html
```

To check the map controls, install Playwright and Chromium, start the planner and run `python tools/check_connection_browser.py`. It checks the walking warning, a search with estimates switched off, both connection choices, a missed bus, the overnight replay and the API example.

The [saved forecasts](connection-forecasts.jsonl.gz) let you check the choices without retraining another team’s model. To repeat the GPS matching you also need the [passage indexes](december-reproduction.md) and the original November and December recordings. Those recordings are private. We have excluded vehicle identifiers from the published comparison.

```sh
python -m tools.connection_study score repeat.csv --saved docs/connection-forecasts.jsonl.gz --october OCT_INDEX --november NOV_INDEX --december DEC_INDEX
python -m tools.connection_study forecast atlas.jsonl
python -m tools.connection_study forecast old.jsonl --checkout ../atlas-ce9b33a
python -m tools.connection_study forecast raftaar.jsonl --planner raftaar --checkout ../raftaar
```

For the second test add `--follow-up` and use the [second forecast file](connection-follow-up-forecasts.jsonl.gz). Each request list has a fixed checksum. Run each forecast in a fresh process with that version’s assets. The saved choices include the Promon reconstruction used here. [Why other published completion counts differ](promon-verification-audit.md)
