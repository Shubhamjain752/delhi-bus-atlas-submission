# Why the November pickup estimates differed

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

This page explains the original 32.51-minute result. Names and scores below refer to the versions in that replay. The subsequent change, including its remaining failures, is evaluated on the [same November requests](november-pickup-revision.md).

On 16 general Delhi searches from 22–24 November 2026, revised Atlas predicted the first pickup more accurately twice and Raftaar did so 14 times. Their mean absolute errors were **32.51 and 8.76 minutes**. The largest difference came from deciding *which* bus the passenger should wait for. On the five searches where both choices led to the same observed bus passage, Atlas had the smaller average error. On the other eleven, Atlas typically promised a pickup well before the first qualifying bus appeared in the recording. These are the frozen November forecasts evaluated in the [original replay](passenger-replay.md).

## Where the 23.75-minute difference came from

Each comparison below uses the same requests for both planners. The two ways of grouping the 16 requests overlap.

| Planning-ahead general searches | Cases | Atlas mean absolute pickup error | Raftaar mean absolute pickup error |
| --- | ---: | ---: | ---: |
| All three planners had a scoreable pickup | 16 | 32.51 min | 8.76 min |
| Same platform, observed line and GPS time bracket | 5 | 7.83 min | 11.53 min |
| Different observed passage | 11 | 43.73 min | 7.50 min |
| Atlas used its timetable fallback | 13 | 38.23 min | 7.75 min |
| Atlas used historical passage times | 3 | 7.73 min | 13.12 min |

Atlas instructed the passenger to wait for one line on 15 of 16 searches. Raftaar offered several on 15 of 16. They chose different boarding platforms eight times. INS Hostel, Naveen Place and Kirti Nagar accounted for 240.15 of the 380.04 total excess minutes of absolute error, or 63%. These counts describe the joint effects of the walk, platform, available lines and forecast time. An observation of a bus at one platform cannot establish that the passenger could have reached another.

Raftaar estimates service frequency by route pattern, day type and hour. Where observations are sparse it applies a discounted timetable frequency. During route search it pools compatible patterns at the boarding and exit stops. A slower line stays in the group when taking it improves the expected wait plus ride. It divides a calibrated wait factor by their combined frequency. The frozen Atlas first found timetable journeys, then simulated the first eligible bus on comparable days in October. For a multi-bus trip it required enough complete historical scenarios to replace the timetable. Even a well-supported alternative could rank behind a scheduled arrival when it fell outside the recommendation's 10% time allowance. [Raftaar frequency estimates](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/build.py#L35-L120) · [Raftaar search](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/raptor.py#L86-L147) · [Raftaar passenger-facing line group](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py#L73-L125) · [Atlas boarding rules at the evaluated revision](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/blob/bee140a9cbfab3165c9259d44bfb020c29548451/transit/boarding_history.py)

## Three general searches with large pickup errors

Times below are Delhi time (UTC+05:30). An observed interval runs from the preceding position to the first position inside the platform area. Predictions were issued at the requested departure. Each planner's modeled access walk determines when its passenger is ready.

| Request | Atlas top choice and observed pickup | Raftaar top choice and observed pickup |
| --- | --- | --- |
| **22 Nov, 14:26, INS Hostel** | Ready 14:29:33 at platform 258. Only 193DOWN to platform 115. Forecast 14:31:05. The first qualifying 193DOWN was seen **16:29:10–16:29:21**. Error 118.18 min. | Ready 14:28:36 at the same platform. Seven lines to platform 4880. Forecast 14:35:54. A 192DOWN was seen **14:28:53–14:29:26**. Error 6.74 min. |
| **23 Nov, 08:43, Naveen Place area** | 764DOWN from Naveen Place to Jharoda Kalan. Forecast 08:48:36. A 764DOWN was seen **09:58:19–09:59:15**. Error 70.18 min. | Seven lines from Baba Haridass Nagar to Najafghar Health Centre. Forecast 08:54:42. An NCR Bahadurgar–Gurugram UP was seen **08:51:20–08:52:04**. Error 3.00 min. |
| **24 Nov, 17:21, Kirti Nagar area** | 908DOWN from Kirti Nagar toward Karampura Terminal. Forecast 17:31:40. A 908DOWN was seen **18:35:01–18:35:23**. Error 63.53 min. | Sixteen lines from Moti Nagar Market toward Moti Nagar Metro. Forecast 17:34:12. A 410UP was seen **17:32:01–17:32:23**. Error 2.00 min. |

At INS Hostel the two first-leg exit platforms share the name *ISBT Nityanand Marg*. Their platform IDs and line sets differ. The entire 192DOWN passage preceded Atlas's modeled readiness by at least seven seconds. To test whether that explained the gap, we replayed the two line sets at the other planner's readiness time. With the later 14:29:33 start, Raftaar's instruction still allowed a 140DOWN at **14:37:26–14:37:48**, followed to its first exit at 14:50:27–14:51:11. With the earlier 14:28:36 start, the first qualifying 193DOWN was still at 16:29. This check holds the walk time constant and retains each planner's exit platform. At Naveen Place and Kirti Nagar, Raftaar's boarding platform appeared in none of Atlas's returned options. The replay identifies where the searches diverged. It cannot establish that Raftaar's modeled approach was walkable, or that an earlier bus never ran. No pair of complete general journeys was observable on these requests.

The busy **PS Mayapuri → Payal Cinema** search isolates the ranking decision. At 14:34 on 22 November both planners started at platform 3752, allowed zero access walking time and chose exit 1871. Atlas ranked the 753DOWN first with zero of nine usable historical days. Its **fourth** option covered the same two platforms, had evidence on all nine days, and included the 775EDOWN. That option predicted arrival at 14:57:07, eight minutes after the first option. Raftaar's six-line recommendation included the 775EDOWN. GPS placed it at the pickup 14:36:17–14:36:50 and at the exit 14:52:24–14:52:35. The first qualifying 753DOWN reached the exit at 15:58:31–15:59:26. Here choosing the supported group would have allowed the earlier witnessed bus. The live results even offered the 775EDOWN as a single matched run in third place. Its position was observed at 14:32:59 and received at 14:33:52, before the 14:34 request. The third option predicted boarding at 14:36:32, inside the eventual GPS interval. The first option still named the 753DOWN. Replaying the fourth historical and third live options through the strict scorer independently recovered the same 775EDOWN pickup and exit in both cases. The [case data](pickup-case-traces.csv) give the exact lines for both top choices.

## Trips where Atlas gave better advice

* **A closer forecast for the same bus.** On 23 November at 08:51 both planners chose the 158UP from Rishi Dharmarth Chikitsalaya to Sannoth Village. Atlas had usable history on 17 of 22 weekdays and predicted 09:02:30. Raftaar's reported frequency was 1.0 bus/hour and its predicted pickup was 09:46:54. GPS bracketed the same 158UP at 09:08:29–09:09:02. Atlas's error was **6.26 minutes**, Raftaar's **38.14**. The bus's exit was unobserved. The other Atlas win among the 16 was the 974UP at Shivaji Park on 22 November, with errors of **0.33 and 8.83 minutes** against the same passage.
* **An earlier observed pickup.** At 14:30 on 22 November both planners sent the passenger from Chander Nagar / Tilak Pul to Janak Cinema, with zero access walking time. Atlas offered 12 eligible lines. Its 890DOWN entered the platform at 14:42:00–14:42:22. Raftaar offered four and its 740EXTDOWN entered at 14:59:17–14:59:39. Atlas's instructions allowed a bus at least **16 min 55 sec earlier**. Neither selected bus could be followed to Janak Cinema. Of 86 busy paired pickups at the same platform, Atlas allowed a clearly earlier observed bus on three, Raftaar on eight and the intervals overlapped on 75.
* **A closer destination estimate.** At 17:40 on 24 November both planning-ahead choices from Guru Ravidass Marg to C Lal Chowk allowed the 433ASTL-KJDDOWN. The bus reached the exit between 17:53:58 and 17:55:04. Atlas forecast 17:55:00 and Raftaar 17:56:54. Their errors against the midpoint were **0.48 and 2.38 minutes**. Both recommendations led to the same observed arrival.

The table uses every request scoreable for revised Atlas and Raftaar in the specified group. The original headline additionally required submitted Atlas to score the same pickup. “Closer” compares absolute errors against each choice's observed midpoint.

| Common requests, revised Atlas vs Raftaar | Scored | Atlas closer | Raftaar closer | Equal |
| --- | ---: | ---: | ---: | ---: |
| Planning ahead, general pickup, including submitted Atlas | 16 | 2 | 14 | 0 |
| Planning ahead, general pickup, two planners | 20 | 4 | 16 | 0 |
| Planning ahead, busy pickup | 88 | 35 | 53 | 0 |
| Planning ahead, busy time on first bus | 33 | 17 | 16 | 0 |
| Planning ahead, busy destination arrival | 32 | 9 | 23 | 0 |
| With positions, general pickup | 17 | 4 | 13 | 0 |
| With positions, busy pickup | 80 | 26 | 54 | 0 |
| With positions, busy time on first bus | 26 | 14 | 12 | 0 |
| With positions, busy destination arrival | 24 | 4 | 20 | 0 |

**Which choice reached the destination stop earlier?** Of the 32 jointly complete busy searches planned ahead, Raftaar's bus reached the common final platform clearly earlier on three and the passage intervals overlapped on 29. With positions, Raftaar arrived clearly earlier on eight of 24 and the other 16 overlapped. There was no observed final-platform win for revised Atlas over Raftaar in either set. An earlier pickup and a closer forecast answer different passenger questions.

## How live information made two choices worse

At **Guru Ravidass Marg on 24 November**, the historical eight-line group had evidence on 22 of 22 weekdays. The observed 433ASTL-KJDDOWN entered at 17:43:31–17:43:53. With the 61 position packets received by 17:40, Atlas instead advised waiting for the OMS(-)DOWN at 17:40:47. Its run start was unconfirmed, its displayed ride used four historical segment estimates, and its first leg had no matched boarding position. The first qualifying OMS(-)DOWN entered at 18:19:33–18:19:55 and reached C Lal Chowk at 18:31:50–18:32:45. The live answer's pickup error was **38.95 minutes**, against **0.80** for history. The broader six-line alternative ranked second in the live results. Scored separately, it recovered the earlier 433ASTL-KJDDOWN at both platforms.

At **Maharaja Surajmal Stadium on 22 November at 14:50**, the historical 32-line group predicted 14:52:30. A 929DOWN entered between 14:52:42 and 14:53:04. Live Atlas switched to the 938ADOWN alone and predicted 14:52:35. This time the bus *was* matched. Its displayed Nangloi fix was observed at 14:48:15 and registered in the selected snapshot received at 14:49:43. Later fixes on that run put it about 545 m from the boarding platform at 14:52:39 and still over 530 m away at 14:58:53. The first 938ADOWN passage meeting the scoring rules was 15:53:55–15:54:28. Its feed label identified a later 15:20 run, while the matched run was labeled 14:10. The error grew from **0.38 to 61.61 minutes**. A rule accepting any matched vehicle would still have made this switch. Whether that particular run served the platform between sparse position fixes is unknown.

Across 82 busy pickups scoreable in both Atlas modes, history was closer on 34, live was closer on 17 and 31 tied. Mean error rose from 10.20 to 14.27 minutes.

## Checking the numbers

The [44 trace rows](pickup-case-traces.csv) cover both planning-ahead forecasts for all 16 general cases and the historical Atlas, historical Raftaar and live Atlas forecasts for four named busy cases. They include full eligible line sets, exact platform IDs, modeled readiness, forecast time, GPS bracket in UTC and IST, receipt time of the first in-radius fix, and its distance from the platform. A negative signed error means the forecast was early. To reproduce the headline, keep the general rows, take the absolute value of `signed_pickup_error_min` and average by planner. To reproduce the wider win counts, join the [full November forecast ledger](november-passenger-replay.csv) on case and information mode, keeping rows with both errors present for the metric. The [public summarizer](../tools/summarize_passenger_replay.py) reconstructs the common-case errors from that ledger.

For these examples we matched 43 distinct pickup or exit brackets in the daily index back to observations in 157 original position packets. Each bracket had positions on the same vehicle, provider trip and directed route. The upper fix was within 45 m of the platform. The index requires the nearest competing stop to be at least 12 m farther away and rejects a gap over 120 seconds between consecutive fixes. The strict scorer also requires a sufficiently clear boarding order, branch and modeled readiness. Raftaar's pickup forecast is reconstructed from its published walk and first wait, reported in tenths of a minute. Walking remained modeled throughout. None of the cases has a passenger observation of boarding, crowding, a safe crossing or final arrival. [GPS index](../tools/index_journey_gps.py) · [Journey scoring rules](../tools/score_heldout_journeys.py)
