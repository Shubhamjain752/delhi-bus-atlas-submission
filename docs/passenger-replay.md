# Which bus should you wait for?

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

Delhi Bus Atlas originally searched the timetable for a bus and used GPS to estimate the ride. That could give good advice once a passenger was aboard while asking them to wait for the wrong bus. On a busy platform, several lines can take you to the same stop. Waiting for one particular number can cost more time than the planner can save by predicting the ride accurately.

This build lets a passenger take the first of several suitable lines. It also says how much past bus activity supports its wait estimate. We tested the change against the submitted Atlas and the shortlisted Raftaar planner. Both did better than the original Atlas on busy routes. Raftaar still had the smaller average error for pickup and arrival on the comparable November searches.

## How the advice changed

Atlas checks the actual boarding and exit platforms, direction and active timetable. If a line can turn back before the passenger’s exit, Atlas leaves it out of that group. Tap **Which buses can I take?** for the line numbers and estimated time on each. The map shows the path of one listed line.

The wait model uses 31.46 million distinct route, platform and minute observations from October. For each comparable weekday or weekend day it asks when the first eligible bus was seen after the passenger could reach the stop. For a change it carries forward the first ride, the connecting walk and a 90-second allowance. The usual arrival is the middle of the usable historical journeys. A slower estimate is shown only with sufficient coverage. The evidence count tells the passenger how many comparable days had usable sightings. Few sightings can mean poor GPS coverage or infrequent service. In that case the timetable remains available.

Some searches failed before Atlas even checked buses. We fixed the handling of coordinates that identify a single boarding platform. When the usual search finds no feasible bus, Recommended now tries a mapped walk of up to 1.6 km at either end and shows the walking time. A passenger’s explicit walking limit takes precedence.

## What we could check in November

We replayed 174 searches on 22, 23 and 24 November. We selected 120 short, busy corridors from October data and 54 more general trips around Delhi. These groups answer different questions. A busy route is easier to check because more buses report positions. The searches were fixed before their results were opened. We repeated them after correcting an issue where an arriving bus that ended its run could count towards a boarding estimate. That repeat uses dates outside training, although we had already seen an earlier version’s results on the same searches. This first comparison uses only the information available when planning ahead. Each planner received the same start, end and departure time.

| What later GPS could verify for all three planners | Searches | Submitted Atlas | Revised Atlas | Raftaar |
| --- | ---: | ---: | ---: | ---: |
| Busy routes, average error in time of first pickup | 64 | 30.22 min | 10.45 min | 8.18 min |
| Busy routes, average error in time on the first bus | 19 | 1.06 min | 1.04 min | 1.42 min |
| Busy routes, average error in arrival at destination, with walking estimated | 18 | 24.30 min | 13.43 min | 10.35 min |
| General routes, average error in time of first pickup | 16 | 30.53 min | 32.51 min | 8.76 min |

Each row uses the same searches across all three columns. An error of ten minutes means the predicted time differed from the GPS-based estimate by ten minutes, early or late. On the 18 complete busy journeys, the destination estimate was within ten minutes on 8 for submitted Atlas, 12 for revised Atlas and 15 for Raftaar. General routes had no complete journey traceable for all three. All three returned a bus on the 120 busy searches. On the 54 general searches they returned buses on 39, 43 and 53 respectively.

Did the new choice get there sooner? On 19 busy searches, GPS followed both versions’ choices to the same final bus stop. The bus recommended by revised Atlas reached that stop clearly earlier on eight. The original choice reached it earlier on one. On ten, the GPS time ranges overlapped. This comparison ends at the bus stop, so it does not depend on an assumed final walking speed.

Raftaar’s code helps explain its advantage. It combines the frequency of lines serving a pair of stops during the route search. Atlas starts with feasible timetable journeys, then uses past sightings to improve the boarding choice. An option missed in the first search can still be missed in the second. The two planners also differ on walking. Raftaar can consider stops up to 2 km away by straight-line distance when there is no nearby stop. Atlas requires a connected pedestrian route. In a separate check of 32 searches where the original Atlas found no trip, 31 of Raftaar’s proposed approaches still lacked a connection on the Atlas walking map even with the distance cap removed. This identifies places to audit. It does not tell us whether a person on the street could cross there. [Raftaar’s search and walking rules](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py)

## What changed with live GPS

We gave revised Atlas and Raftaar the same vehicle-position packets that had reached the recorder by each departure. We checked the packet histories on all 174 requests against the original files. Each planner applied its own rules about when to trust an update. Raftaar used live data on 38 searches and used its historical answer on the other 136.

| Later GPS check on busy routes | Searches both could score | Revised Atlas error | Raftaar error |
| --- | ---: | ---: | ---: |
| Time of first pickup | 80 | 14.55 min | 7.43 min |
| Time on the first bus | 26 | 1.00 min | 1.53 min |
| Arrival including estimated walking | 24 | 18.12 min | 8.97 min |

Of the 24 complete journeys, 12 Atlas predictions and 20 Raftaar predictions were within ten minutes of the simulated arrival. Their buses reached the same final platform in all 24 cases. Raftaar’s reached it clearly earlier in eight. The ranges overlapped in the other 16. For the 17 general trips with comparable pickups, the average errors were 31.34 minutes for Atlas and 8.43 minutes for Raftaar.

We also compared Atlas against itself. On the same 82 busy pickups that GPS could settle with either setting, adding the live feed raised its average pickup error from 10.20 to 14.27 minutes. On 28 comparable first rides, the ride-time error improved from 1.17 to 1.04 minutes. Atlas changed the lines or platforms in its first recommendation on 104 searches when the live feed was enabled. Only six first recommendations displayed a position matched to a bus the passenger was to board. A recent report about speed elsewhere on the route can help with the ride while saying little about when the next bus will reach the passenger. Improving that distinction is the most important remaining boarding problem.

We tested a narrower rule on the saved forecasts. Each time live GPS would switch the recommended lines or platforms, we kept the historical choice unless Atlas matched a position to the first bus on the new itinerary. On 79 comparable busy pickups, average error fell from 14.66 to 10.52 minutes. Using history throughout gave 10.46 minutes and Raftaar gave 7.47. On 17 general pickups the rule made the error slightly worse, from 31.34 to 32.12 minutes. This experiment used the same recordings that suggested the rule. It remains outside the passenger app pending a test on new dates that also checks cancellations and skipped stops.

## How the change held up in October

The October comparison used 756 searches over seven held-out days, including 126 around 1:15 a.m. Atlas returned a bus on 526 searches, up from 489. GPS could trace 55 of the original first choices and 54 of the revised ones to the end. Only 27 searches had complete traces for both versions. On those 27, average arrival error fell from 49.66 to 31.04 minutes, and the number within ten minutes rose from six to eleven.

That is a useful gain on the measured searches. It remains a small and uneven sample. Resampling the seven dates gave a range from a 43.64-minute improvement to a 1.42-minute worsening in average error. The [October results](october-passenger-replay.json) include failures, overnight coverage, transfer checks and the number of GPS observations behind each figure.

## One difficult departure

For Rohini Sector 22 to Azadpur at 5:30 p.m. on 24 November, the revised planner recommended staying on the direct 102ADOWN. It estimated 6:47 p.m. at the destination. Even with the 41 position updates received by 5:30, GPS had yet to confirm that departure. We could not trace the direct bus from the boarding stop that evening.

In Earliest arrival mode Atlas offered the 808STDOWN and a change to the 174DOWN. Its forecast saved just 35 seconds and added about 15 minutes on foot. The first qualifying 808 sighting after the passenger could reach the stop came around 6:29 p.m., on a later run than the one Atlas expected at 5:45. The recording also showed a later 174 at the change, but we could not follow it to the exit. GPS supports keeping the warning about the first bus. It cannot settle which itinerary actually arrived first.

## What GPS measures

We save each planner’s first choice before scoring it. Later GPS must place an eligible bus at the correct platform after the modeled walk. For the ride, the same vehicle must reach the exit. For a change we repeat the check after the first ride and a feasible transfer. A missing bus, an uncertain order or a gap at the exit stays in the results as unresolved. We never replace the first choice with an easier option to score.

Walks follow the planners’ estimates. GPS measures the movement of buses. No rider recorded a boarding, an actual walk or a door-to-door arrival. The three November recording windows give evidence about those dates. They cannot establish a Delhi-wide winning planner.

## How to check the findings

The [November ledger](november-passenger-replay.csv) lists all 870 first-choice records, including requests that returned no journey. Three planners supplied planning-ahead results and two received recorded live positions. Each record includes the recommended lines, modeled walking time, predicted arrival and the part GPS could settle. A blank error means there was insufficient evidence. A negative signed error means the prediction was early. The averages above use the size of each error.

To reproduce the common-case averages from the CSV, run the following from the project root. This requires only Python.

```sh
python tools/summarize_passenger_replay.py docs/november-passenger-replay.csv
```

For an independent October replay, the [756 search requests](october-replay-queries.json) include overnight, morning, midday and evening trips from 25–31 October. The boarding model can only see sightings from before 25 October on these dates. Use the [October data instructions](october-eta-candidate.md#reproduce-the-experiment) for the official archive, timetable and the weekday and weekend ride-time files trained on 1–24 October. The commands below preserve the forecasts before opening the GPS observations used to score them.

```powershell
New-Item -ItemType Directory -Force study/candidate | Out-Null
Copy-Item docs/october-replay-queries.json study/candidate/cases.json
python tools/freeze_journey_holdout.py --atlas-root . --fit data/eta-candidates/october-2026/fit-01-24 --output study/candidate
$days = 25..31 | ForEach-Object { "2026-10-$_" }
python tools/index_journey_gps.py --days $days --output study/passages --scratch study/scratch
python tools/score_heldout_journeys.py study/candidate/forecasts.jsonl study/passages study/candidate/scores.jsonl
```

Run the freeze separately for a baseline version, using its own checkout and data directory. Put its case manifest, forecasts and scores in `study/submitted`. Run `python tools/compare_challenger_journeys.py study` to compare only searches both versions could score. The GPS index stays on the machine that holds the original archive.

## What Promon reported

On their own 600 held-out October searches, Promon’s authors could trace 406 planning-ahead first choices. Their average arrival error was 23.19 minutes and 43.6% fell within ten minutes. With live information they traced 384, with an average error of 20.57 minutes and 48.2% within ten minutes. Their searches and GPS scoring rules differ from ours, including how they extend traces near terminals. We have used the authors’ final figures. Their trained model was absent from the submission, so we have no head-to-head result for Promon on our 174 searches. [Promon’s published results](https://github.com/aoi01/transport-stack-hackathon-2026/tree/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth) · [Raftaar’s routing code used in our replay](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py)
