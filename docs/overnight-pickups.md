# Testing the wait for a specific line

A route search can hide a poor prediction by switching to another stop. Here we fix the stop, route and minute. Everyone starts on the platform. There is no walk, exit, transfer or live vehicle update. This test isolates a single calculation. [Results in context](first-bus-comparison.md)

## Choosing the questions

For 25–31 October 2026, we find each route and stop with a scheduled pickup in the next hour. We respect the service calendar, the pickup flag and trips that continue after midnight. We sample pairs from that list before opening the GPS observations for the test.

The development set used 30 pairs at 15 minutes past midnight, 1, 2, 3, 9 and 13 hours on each date. On these 1,260 examples, looking a whole day ahead sometimes confused the next night’s service with the current one. Of the shorter alternatives we tried, eight hours worked well across long and short gaps. This is an observation window, never advice to wait eight hours.

For the final set we moved each search half an hour later, removed route and platform pairs used in development and in the first legs of the preceding comparisons, and drew 60 per hour. The [fixed list](overnight-pickup-requests.csv) contains 2,520 questions and 2,217 distinct route and platform pairs. The dates had been used before. These are new questions on the same network.

## What each method sees

* **Atlas** uses earlier weekdays for weekdays and weekends for weekends. It checks times every two minutes within ten minutes of the requested time. Each check looks for the next recorded bus of that line at that platform. The forecast is the middle wait among checks with a report in eight hours. It requires sightings on at least three dates. The passenger sees how many dates supplied evidence. The study uses the timetable if the estimate is missing. This happened in 28 of the 1,890 scored cases.
* **Shorter Atlas check** takes the middle wait across all checks within three hours. A missing report counts as a wait beyond that limit. If the middle wait is beyond the limit, the study uses the timetable. The improvement combines the longer window and a change in how missing records count.
* **Raftaar calculation** adds the hourly frequencies of the specified line’s boarding patterns above its minimum frequency. It divides the published wait multiplier by that rate. We use the project’s day classification and released frequency data, which overlap the test dates. No eligible rate means no prediction. The full planner can combine different lines and avoid rare services. [Source](https://github.com/gyanps/raftaar/blob/73ea13145f8aedebbfc03eed481d465eaa2b0c43/raftaar/planner/journeys.py#L85-L115)
* **Promon calculation** calls its published `PassageTimetable.wait` with the reconstructed October history. It takes a median from at least three comparable dates with a sighting within four hours on that date. We leave out ambiguous stop sequences and cases where that function supplies no estimate. A full Promon search has other ways to estimate a wait and can change routes. [Source](https://github.com/aoi01/transport-stack-hackathon-2026/blob/4417c3c9089f76f28a95e2be3d7c3cfd17b5fb5b/src/tsh/waitmodel.py)

The timetable supplied all 2,520 reference times. Atlas had historical estimates for 2,136, the Raftaar calculation returned 1,587 and the Promon function returned 1,753. We compare like cases by keeping only questions with the required predictions and a later GPS match. A question can appear in more than one comparison.

## Scoring and limitations

Use the first passage of the requested line at the platform after the search. If its GPS interval overlaps the start or extends beyond eight hours, leave it unscored. Use the interval midpoint, take the absolute error and average in minutes. We also report what happens if we count only passages within four hours. This excludes many long gaps and favours forecasts suited to shorter waits.

These are sightings. A bus may have passed without a usable report, served a different branch or been full. There is no evidence of passenger boarding. Two thirds of the questions are overnight, which makes this an unusually demanding test. For normal trip planning use the separate journey comparisons.

## Repeating the calculations

Start from the [project setup](../README.md#run) and the [October passage indexes](december-reproduction.md). The public questions are sufficient to run the Atlas forecasts. Checking outcomes requires the original GPS data.

```sh
python -m tools.overnight_pickups forecast docs/overnight-pickup-requests.csv predictions.csv
python -m tools.overnight_pickups score predictions.csv OCTOBER_INDEX scored.csv
```

To include both other methods, install their dependencies, point `RAFTAAR_ARTIFACTS` to the released bus data and run the following between those two commands. Score `combined.csv` instead of `predictions.csv`. The Promon reconstruction requires its timetable, processed patterns and earlier passage index (`seconds.npy` and `index.parquet`). We do not distribute that reconstruction or claim the original trained model’s score.

```sh
python -m tools.compare_wait_methods predictions.csv combined.csv RAFTAAR_CHECKOUT PROMON_CHECKOUT PROMON_HISTORY GTFS_DIRECTORY
```

The [breakdown](overnight-pickup-results.csv) uses seconds in column names ending in `_s` for the input methods. Reported errors are in minutes. The rows labelled “extended only” cover questions where the new calculation changed the earlier estimate. To reproduce the three-way table, keep rows with non-empty `observed_s`, `raftaar_s` and `promon_s`, then compare each method with `observed_s`. For the shorter comparison also require `observed_s <= 14400`.
