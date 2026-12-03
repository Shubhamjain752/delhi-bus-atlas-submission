# When is it worth walking to another stop?

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

On 3 December a passenger starting near Sheikh Sarai at 6:44 a.m. had two plausible places to board. Atlas recommended Sheikh Sarai More and a change of bus. Raftaar suggested walking to Shaheed Bhagat Singh College and taking a direct bus towards Andrews Ganj.

The earlier comparison made these walks sound almost identical. It compared 100 seconds on Atlas’s street map with 108 seconds from Raftaar’s distance estimate. On the same Atlas map, the college walk takes five minutes. That makes the extra walk 3 minutes 20 seconds. The map may be missing a shorter way.

## Why the direct bus disappeared

Atlas had the bus in its timetable. The problem was the walk after getting off. The destination was 171 metres in a straight line from Andrews Ganj Shiv Mandir / Ansal Plaza. The nearest piece of the walking map was a short crossing disconnected from the rest of the network. Even trying a street 18 metres away produced an 8.7 km detour. The local map marks several nearby roads private. We could not establish a continuous public walking route within the search limit.

The earlier planner could show a bus to a nearby stop only when it found no complete journey. Finding a longer journey via South Extension therefore hid the direct alternative. Now a passenger who knows the last walk can compare the two. The direct option shows the time at the bus stop and how long the final walk could take before the advantage disappears.

GPS placed a 544 at the college between 6:48:52 and 6:50:52. The five-minute walk ends at 6:49, inside that interval. Catching that bus was possible. We could not follow it to the exit. At Sheikh Sarai More the first eligible bus we could trace came around 7:19, nearly half an hour after Atlas expected a pickup. An earlier bus may have gone unrecorded. [Original forecasts and GPS intervals](holdout-fresh-cases.csv)

## What the passenger sees now

The first complete journey starts at the college. It involves 3 minutes 20 seconds more walking than the previous recommendation and predicts arrival 61 seconds earlier. More importantly, Atlas had enough historical observations to estimate both pickups on 22 of 22 comparable weekdays. On the old route it had to rely on the timetable for the change at Nehru Place.

| Choice at 6:44 a.m. | Predicted pickup | First matching pickup in the recording | Predicted finish |
| --- | --- | --- | --- |
| Previous Atlas, Sheikh Sarai More via Nehru Place | 6:49:30 | 534 at 7:19:00–7:19:11 | 7:21:29 |
| Revised Atlas, college via Central School | 7:00:30 | 419 at 7:05:39–7:06:23 | 7:20:28 |
| Raftaar, college to Andrews Ganj | 6:55:54 | 544 at 6:48:52–6:50:52 using Raftaar’s shorter walk | 7:10:00 |

For the revised choice, GPS put the 419 at Central School between 7:13:31 and 7:13:53. A CBD Circulator 3, one of the suggested onward lines, came through between 7:20:55 and 7:21:17. That allows enough time for the change. It reached South Extension between 7:23:50 and 7:24:23. Adding the estimated 4 minutes 14 seconds on foot gives a simulated finish of 7:28:04–7:28:37. The prediction was about eight minutes early. The previous Atlas connection and Raftaar’s final arrival remain unresolved.

Atlas also shows the direct 544 or 580 from the college. It estimates arrival at Andrews Ganj at 7:13:52. A final walk under 6 minutes 36 seconds would beat the fastest complete estimate. This comparison uses predicted times. A passenger still needs to know a way through.

To reproduce this search, enter `28.533939,77.230846` and `28.566949,77.225115`, choose 3 December 2026 at 6:44 a.m. Delhi time and select Recommended. The original forecasts remain in the earlier study.

## How Atlas compares stops

The search used to discard some boarding and exit pairs while it was still using timetable waits. When Atlas later estimated the wait from previous buses, it could no longer recover a stop it had discarded.

* For direct services, Atlas keeps different boarding and exit pairs until it has estimated the wait at each platform. It adds the walk to the stop, wait, ride and final walk.
* For journeys with a change, the extra search considers feeders from each starting platform and allows for the scheduled wait between buses. At a shortlisted interchange it checks the mapped transfer walk, connection allowance, onward departure and possible exits. Busy areas still have a limit on the number of interchanges examined.
* Earliest arrival sorts complete journeys by finish time. Recommended also values a shorter walk. A saving of at least 10% can put the faster journey first even when the two walks are close in length. Evidence about the pickup can affect the final order.
* If the first pickup has historical evidence but the change relies on the timetable, Atlas looks for an earlier journey with stronger evidence. It must have usable pickup history throughout on at least 80% of comparable days, add less than five minutes on foot and require no extra changes. A live vehicle match takes priority. These thresholds are design choices. The percentage describes coverage.
* When a direct bus stops within 400 metres of the destination and the last walk is missing, the straight-line distance only screens for a possible time saving. The option stays separate and respects the requested walking radius. Its finish time at the destination remains unknown.

[Search and transfer logic](../transit/router.py) · [Historical waits](../transit/boarding_history.py) · [Walking preferences](../transit/preferences.py) · [Journey API](api.md)

## Did the change help on other journeys?

Raftaar still led on average. The wider search changed the recommended sequence of stops on 14 of 174 requests. Both Atlas versions returned a complete bus option on 154 requests each. Raftaar returned a bus on 173 and a walk on one. A returned option only means the planner found a journey.

The table compares the same requests across all three planners. Each number is the average size of a timing error in minutes. Smaller is better.

| Test | Comparable requests | Previous Atlas | Revised Atlas | Raftaar |
| --- | ---: | ---: | ---: | ---: |
| First pickup, 23 October | 37 | 8.58 | 8.58 | 7.75 |
| First pickup, 3 December | 63 | 13.77 | 13.53 | 12.53 |
| First pickup, combined | 100 | 11.85 | 11.70 | 10.76 |
| Simulated finish, combined | 20 | 12.45 | 12.45 | 10.03 |

The small pickup gain depends on which trips we can score. Across all 112 pickups comparable between the two Atlas versions, the revision improved one prediction, worsened two and tied on 109. Average error rose slightly from 13.19 to 13.23 minutes. All 25 comparable finish predictions tied on error. The final rule that favoured the college connection changed none of these 174 first choices beyond the wider search. Its benefit outside the development example remains unproven.

Comparing just revised Atlas and Raftaar gives 101 pickups. Atlas was closer on 43, Raftaar on 57 and one tied. Mean error was 11.59 and 10.69 minutes respectively. For the 20 comparable finishes, Atlas predicted the time more closely on six, Raftaar on 13 and one tied. When we ask which journey could actually finish sooner, 19 time intervals overlap. Raftaar has the only clear earlier finish.

### The clearest loss was at Karol Bagh

At 6 a.m. on 3 December, Atlas allowed 163 seconds to walk to Karol Bagh Terminal and 164 seconds to Jhandewalan. Atlas considered both. It expected the Jhandewalan pickup four minutes earlier, but predicted a longer ride from there. It put Karol Bagh first by just 20 seconds at Super Bazar. Both options had usable history on all 22 weekdays.

Raftaar put Jhandewalan first. GPS tracked a 355 from there to Super Bazar around 6:32–6:33. The first qualifying bus we could trace from Karol Bagh reached the same exit around 7:15. We replayed Atlas’s second choice separately. It matched that earlier 355 and predicted its pickup within 12 seconds of the observed midpoint. We kept the original first choice in the score. With no positions supplied at planning time, Atlas had little basis for treating a 20-second lead as decisive.

This was one of the 24 midpoint requests. Atlas could map walks within 1.1 km to both sampled stops in 12 cases, to one in five and to neither in seven. Just one of the 24 had comparable finishes for all three planners. It accounts for most of the combined finish-error gap.

### Where the predictions differed

| December case in the ledger | What the bus records showed |
| --- | --- |
| Mithapur Chowk, nearby-07 | Both planners chose the same stops. Atlas missed the first D-060 by about 6 minutes and Raftaar by 42. The exit was unresolved. |
| Ishwar Colony, nearby-86 | Raftaar offered more lines. A 741 was visible around 6:27. The first eligible 992 for Atlas appeared around 7:28. Raftaar’s pickup error was about 15 minutes and Atlas’s was 71. |
| Saraswati Vihar, nearby-49 | The revision allowed a change and included the 761. Pickup error fell from about 25 minutes to 6. Raftaar was within a minute. GPS could not settle the finish. |
| Kakrola More, nearby-60 | Both Atlas versions chose the 783. The revised journey expected it about 21 minutes earlier. The first qualifying sighting came around 7:09. Pickup error grew from about 30 to 50 minutes. |

The next test should focus on close choices like Karol Bagh. When two stops predict similar finishes, measure how often each leaves a passenger waiting much longer than expected. Test whether fresh upstream sightings available at departure help distinguish them. Use another set of trips before changing the ranking again.

## How we checked the recommendations

We saved the first choice from each planner for the same points and departure. Both Atlas versions used the same maps, timetable and historical data for each date. Raftaar used its published serving files. We replayed past requests without live updates. Later bus positions supplied the observations for scoring. The Sheikh Sarai example was a development case and is excluded.

The first 150 requests included 100 short journeys on frequently scheduled routes and 50 other trips. We then drew 24 more starts halfway between consecutive bus stops 150–550 metres apart in a straight line. Street access can still differ. The second sample tests situations where a passenger has a reason to compare nearby stops.

We fixed the wider search before scoring the first sample. After inspecting the October results and the Sheikh Sarai example, we added the preference for an earlier journey with evidence for both buses. We fixed that rule before reading the December scores. We reran requests where the first choice mixed historical and other boarding estimates. Only these could trigger the new rule. The ledger marks reused forecasts and retains their original calculation times.

The October replay uses the morning of 23 October, with Atlas history restricted to earlier dates. Raftaar’s training may overlap October. The December replay uses new requests on a morning recorded in an earlier study. Both planners could use October history. These are retrospective comparisons. Neither sample represents all hours or all of Delhi.

We count a pickup when the earliest qualifying bus we can trace reached the specified platform after the modelled walk. For a change we carry forward the observed arrival interval, mapped or estimated walk and a 90-second allowance. We exclude ambiguous pickups and connections that miss an explicit boarding deadline. A finish needs evidence through the last bus exit. We add each planner’s estimated final walk. Missing sightings stay unscored.

Error is the absolute difference between the prediction and the middle of the observed interval, averaged across comparable requests. To judge which journey could finish earlier we require the two finish intervals to be separate. Overlapping intervals leave the order unresolved. A more accurate prediction can still send someone on a slower trip.

The previous Atlas uses the search from `33243dd`. Raftaar uses `46acff6`. The first sample used seed 9138972 and the midpoint sample used 615902. The ledger includes every request, the suggested lines, platform IDs, GPS intervals, signed errors in seconds and missing outcomes. Negative errors mean the forecast was early. The October and December observation windows end at 10:30 a.m. and about 7:34 a.m. respectively. Later arrivals can be missing for that reason.

Run `python tools/summarize_nearby_replay.py` to check the errors against the intervals and reproduce the tables. Add `--new-pairs` to exclude five pairs previously sampled in the earlier study and one repeated pair. Across those 168 distinct new pairs, all three have comparable pickups for 94. Their mean errors are 11.65, 11.48 and 10.62 minutes in the same order as the table.

[Every request and result](nearby-stop-replay.csv) · [Recalculate the comparisons](../tools/summarize_nearby_replay.py) · [Earlier replay protocol](holdout-fresh-results.md)
