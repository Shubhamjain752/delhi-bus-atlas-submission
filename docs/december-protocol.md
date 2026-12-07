# A fresh test of route coverage and journey times

Registered on 5 December 2026 in Delhi before computing the new requests' forecasts or opening their GPS outcomes. This is a local, retrospective registration. It has no independent timestamp. It holds out **pairs of places**. The dates, parts of the city and published models have appeared in earlier work. Nothing in this panel may be used to select a model, a walking rule or a search limit for this comparison.

## Sampling

Use the 192 requests marked `fresh` in [the request list](december-requests.csv). Keep requests with missing plans and missing observations. Never replace a request. The other 21 rows are exactly the test cases in the [previous comparison](joint-comparison.md) for which Raftaar returned a route and the published Atlas did not. They measure recovery on known misses and never enter the new score.

Draw 24 trips per day on 25–31 October and 3 December 2026. Each October date has four requests around each of 00:40, 07:45, 09:15, 13:20, 17:45 and 19:30. Jitter by up to 12 minutes. December has 24 around 06:03 because that recording runs only from 05:39:39 to 07:34:39. Use Delhi civil time throughout.

Each day has eight examples of each kind, drawn with seed 59173041 from the old GTFS schedule and walking map.

* **Busy** starts and ends at platforms 2–7 km apart, 4–14 calls apart on a frequently scheduled pattern. Frequency here ranks patterns by total timetable trips, without checking service at the requested time.
* **City** uses mapped pedestrian nodes 4–12 km apart near independently sampled platforms.
* **Long** uses such nodes 13–28 km apart. The two reference platforms share no timetable pattern. A direct service near those platforms can still be possible.

Distances are approximate straight lines. For city and long trips both endpoints must be 30–450 m from their reference platforms. Never test walk connectivity, planner success or bus observations when drawing. Reject a pair when **both** endpoints fall within 200 m of a previous pair, in either order. Also apply that rule within the new sample. The [exclusion file](december-exclusions.csv) is the union of earlier joint, Promon, October, November, wait, nearby, pickup and whole-journey study coordinates available here. Expand named stops to matching platforms. It contains synthetic requests only. The mix deliberately includes difficult trips. It does not estimate the share of Delhi riders served.

## What counts

Freeze each arm before opening any fresh outcomes. Use each planner's first general recommendation with no live positions. Retain the original inputs, code and asset hashes. Never choose a later option using GPS. Compare the published Atlas at `fa1ae07` with its original walking assets and one change, the revised default with up to three changes, and native Raftaar at `46acff6` with its packaged assets and usual maximum of two changes. Atlas uses Recommended, five returned options and 90 seconds of transfer allowance. Record separately any extra coverage from explicitly opting into estimated walks. Count that separately on the fresh requests and on the earlier 21 misses.

Measure bus-plan coverage on all requests. Keep mapped walks with inferred crossing access or uncertain sidewalks identifiable. Keep estimated links separate from mapped coverage. Raftaar estimates walking distances. No walk has been timed by an observer. Also report the number with a strict pickup and a strict simulated finish over the full denominator.

Use the same strict [GPS replay](../tools/score_heldout_journeys.py) for every planner. Allow up to four hours from requested departure, capped at the end of the recording. Start after each planner's access walk. Follow the earliest witnessed eligible bus in the advertised direction. Require an approach and an unambiguous order, branch and readiness. Never skip an uncertain first bus to find a better trace. Follow that vehicle to a GPS entry at its advertised exit. Use only alternatives included in the first forecast (`boarding_options`), with their own lines, exits and final walks. Separate `other_exits` suggestions, conditional trips and incomplete directions are outside that forecast. Require the entire pickup bracket to meet any per-line connection deadline. A failed later connection can still leave a scoreable first pickup. Add each change's own walking time and 90 seconds, even for zero-distance changes. Remove Raftaar's built-in transfer penalty from displayed transfer walk time before adding the common allowance. Keep each original forecast time unchanged. Add the specified final walk to the last exit interval.

Report pickup and destination errors in minutes against the midpoint, with coverage, mean and median absolute error and closer counts on requests scoreable for **both** arms in each comparison. Count earlier finishes only for disjoint time ranges. Report overlap separately, plus the mean midpoint time difference. Compare revised default with previous Atlas and Raftaar. Break out December, after midnight, weekend, distance groups and number of changes. Report direct and transfer evidence separately. The unit is a request, not an independent bus or service day. No significance claim is planned.

December falls outside both planners' October histories. Raftaar's published assets may include evaluation dates in October. The December recording is short and can censor long rides. GPS coverage differs by route. Results describe recorded buses with assumed walks. They cannot establish real boarding, street access, crowding, actual walking time or citywide superiority.
