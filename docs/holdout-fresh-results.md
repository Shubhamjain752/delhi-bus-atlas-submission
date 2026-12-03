# First-pickup and journey replay on new Delhi requests

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

Atlas commit `33243dd` issued all 18 forecasts in the 06:43–06:48 December panel before departure. On 11 pickups witnessed for both planners, Atlas missed by 15.70 minutes on average and Raftaar by 11.53. Raftaar was closer on 8 of the 11. GPS verified both routes to the destination on only one request. Its arrival error was 18.02 minutes for Atlas and 15.98 for Raftaar.

The [case ledger](holdout-fresh-cases.csv) contains 1,164 planner/request records, including every missing result, the original route options, actual computation clocks, observed lines and GPS intervals. The [score table](holdout-fresh-scores.csv) supplies date-specific, timetable-frequent, route-corridor and random-city results with paired denominators, including the two-planner comparisons.

## Forecast accuracy

Mean absolute errors, in minutes, use cases shared by current Atlas / prior Atlas / Raftaar in that order. Destination adds each planner’s modeled final walk. The deadline-sensitive score requires the whole eligible pickup bracket to fit its issued connection deadline. The CSV also retains the original registered scores.

| Panel | Registered | Shared pickups | Pickup MAE, current / prior / Raftaar | Shared arrivals | Arrival MAE, current / prior / Raftaar |
| --- | --- | --- | --- | --- | --- |
| 2026-10-19 October repetition | 54 | 29 | 4.86 / 11.18 / 4.36 | 10 | 4.49 / 4.49 / 4.43 |
| 2026-10-21 October repetition | 54 | 30 | 7.38 / 8.86 / 6.91 | 14 | 9.82 / 9.57 / 6.16 |
| 2026-10-22 October new requests | 36 | 26 | 10.44 / 10.31 / 5.09 | 15 | 9.49 / 14.11 / 1.82 |
| 2026-12-03 06:05 original | 54 | 25 | 12.43 / 12.51 / 11.72 | 5 | 12.21 / 12.21 / 14.71 |
| 2026-12-03 06:05 original live | 12 | 6 | 16.30 / 17.10 / 11.46 | 1 | 2.89 / 2.86 / 4.11 |
| 2026-12-03 06:43 new requests | 18 | 8 | 16.08 / 15.60 / 8.28 | 1 | 18.02 / 18.02 / 15.98 |
| 2026-12-03 06:43 new live | 18 | 9 | 17.58 / 14.07 / 11.06 | 1 | 17.63 / 17.63 / 15.68 |

## What changed with positions on the same request

Each row compares the same planner on the same scoreable requests. The first value is history-only and the second adds the position packets received by issue. No later packet informs either forecast.

| December departure window | Planner | Paired pickups | Pickup MAE, history / positions | Paired arrivals | Arrival MAE, history / positions |
| --- | --- | --- | --- | --- | --- |
| 06:05 | Current Atlas (33243dd) | 7 | 15.13 / 15.13 | 1 | 2.89 / 2.89 |
| 06:05 | Raftaar (46acff6) | 10 | 9.22 / 9.22 | 1 | 4.31 / 4.11 |
| 06:43 | Current Atlas (33243dd) | 10 | 17.17 / 17.07 | 1 | 18.02 / 17.63 |
| 06:43 | Raftaar (46acff6) | 13 | 9.84 / 9.84 | 2 | 11.56 / 11.31 |

At 06:05, a chosen Atlas bus leg had a matched position on 0/12 requests and a live segment-time input on 5/12. Raftaar’s native live-readiness check passed on 12/12 requests. At 06:43, a chosen Atlas bus leg had a matched position on 2/18 requests and a live segment-time input on 7/18. Raftaar’s native live-readiness check passed on 18/18 requests.

## When passengers could have reached the same platform

One December miss shows why the boarding platform still matters. At 06:44 on 3 December, Atlas gave the passenger a 100-second walk to Sheikh Sarai More and a choice of four lines, followed by a change at Nehru Place. It predicted a pickup at 06:49:30. The first eligible bus we could trace there was a 534DOWN at 07:19:00–07:19:11. Raftaar gave the passenger a 108-second walk to Shaheed Bhagat Singh College and a direct journey. GPS placed its 544DOWN there at 06:48:52–06:50:52, at least 28 minutes before the witnessed Atlas pickup. Neither bus could be followed through to the passenger's destination. The eight extra seconds of estimated walking were a small part of this difference. [Forecasts and GPS times, request `2026-12-03-supplement-13`](holdout-fresh-cases.csv)

These comparisons follow the first eligible witnessed bus offered by each planner. A platform winner needs strictly disjoint GPS intervals at the same final platform. Different final stops have a separate comparison after adding modeled walks to the common destination. Counts are Atlas earlier / Raftaar earlier / overlap.

| Panel | Both completed | Same final platform, GPS | Different exits, modeled destination |
| --- | --- | --- | --- |
| 2026-10-19 October repetition | 12 | 0 / 0 / 9 | 1 / 2 / 0 |
| 2026-10-21 October repetition | 16 | 3 / 2 / 10 | 1 / 0 / 0 |
| 2026-10-22 October new requests | 15 | 1 / 3 / 10 | 0 / 1 / 0 |
| 2026-12-03 06:05 original | 6 | 0 / 1 / 5 | 0 / 0 / 0 |
| 2026-12-03 06:05 original live | 1 | 0 / 0 / 1 | 0 / 0 / 0 |
| 2026-12-03 06:43 new requests | 1 | 0 / 0 / 1 | 0 / 0 / 0 |
| 2026-12-03 06:43 new live | 1 | 0 / 0 / 1 | 0 / 0 / 0 |

- On `2026-10-21-00` (October repetition), the GPS-followed Atlas option was 480UP from Tughlaq Crescent, 09:19:34–09:19:45 IST. The Raftaar option was 433UP from Tughlaq Crescent, 09:21:05–09:21:27 IST. Atlas reached Gupta Market at least 1 min 20 sec earlier.
- On `2026-12-03-38` (06:05 original), the GPS-followed Atlas option was 989DOWN from Madipur Village / CARI / P B Enclave, 06:46:57–06:47:19 IST. The Raftaar option was 989DOWN from Shivaji Park, 06:28:17–06:29:01 IST. Raftaar reached Faiz Road at least 17 min 56 sec earlier.

Two October comparisons were also checked directly against the current commit and Raftaar’s full eligible line group.

- The earlier Atlas build offered 479UP at Moti Bagh. The current build offers 984AUP, TMS(-)DOWN, 392UP, GURGAON TO ANAND VIHAR ISBT DOWN, 392STLUP, 763UP. The 479UP arrival bracket belongs to the earlier build.
- `2026-10-21-04`. The witnessed 984AUP from Moti Bagh reached AIIMS Ring Road (platform 2839) at 08:52:07–08:52:18. The witnessed 874EUP from Raftaar’s offered group at South Moti Bagh (Ring Road) / Moti Bagh / Rao Tula Ram Marg reached the same platform at 08:52:44–08:52:55. The intervals are separated by at least 0 min 26 sec.
- `2026-10-22-05`. The witnessed ML06UP from Amrit Vihar Colony reached Jharoda Dairy Crossing (platform 1139) at 08:53:52–08:54:02. The witnessed 945UP from Raftaar’s offered group at Amrit Vihar Colony reached the same platform at 09:00:47–09:01:09. The intervals are separated by at least 6 min 45 sec.

## How to interpret the dates

- **December 3, 06:43–06:48 IST.** The 18 requests were fixed at 06:21:19. The current commit finished its history forecasts at 06:31:30. Its corresponding positions-only comparisons are later computations using packet prefixes locked at each of the six actual issue times.
- **December 3, 06:05–06:16 IST.** The original 54 requests were fixed at 05:38:52 and the earlier Atlas build completed its history forecasts at 06:02:08. The current commit was frozen later and recomputed these 54 plus the registered 12 positions-only cases before December outcomes were opened. Completions in the ledger distinguish the actual advance forecasts from the later evaluations. The 18 later requests have different origin/destination pairs but draw on the same recording date and have a shorter observation horizon.
- **October.** Atlas used only 10–13 October ETA training dates and a boarding-minute asset truncated before 19 October. The 19 and 21 October cases are repeated diagnostics for the current commit, while 22 October was a new query-outcome comparison after freezing the variants. Earlier fleet studies included October data. Raftaar’s published validation trained through 24 October, while its serving fit uses October events and differs from that validation fit. These dates overlap Raftaar training. December is later than both planners’ fitting periods.

## Source and limits

The October archive was indexed from 08:00–10:30 IST. Observed platform-entry counts were 19 October 207,565, 21 October 194,787, 22 October 199,811. The December capture ran from 05:39:39 to 07:34:39 IST, with 231 received public position packets, 400,032 eligible fresh position reports and 54,358 platform entries. The longest interval between receipts was 37 seconds. The raw packets and vehicle identifiers stay local. [Public position feed](https://github.com/reclaimchennai/India_GTFS#live-feeds-gtfs-realtime) · [Raftaar sources](https://github.com/gyanps/raftaar/tree/46acff687c4e3da8068da7354db809bb56bdaf30)

Two thirds of each cohort used short corridors drawn from frequently scheduled patterns. The other requests used route-aligned and random city map points. Scoring requires a fresh position, a unique platform within 45 m and the same continuous vehicle run for a confirmed exit. Missing GPS can hide an earlier service. Rider boarding and actual walking times were not observed. Across the listed current-Atlas panels, 0 first-choice recommendations included an explicit line deadline, and 0 previously scored recommendations lost an endpoint under the conservative deadline check. In the score CSV, “all” includes the two-thirds timetable-frequent stratum, while “general” includes the route-aligned and random city requests. All times are in India Standard Time.

The Atlas request used the balanced preference and allowed one transfer. Raftaar retained its native first option, including grouped lines and up to three buses. At each change the scorer carried forward the witnessed arrival interval, modeled transfer walk and a common 90-second allowance. The GPS recorder kept local receipt clocks separately from provider observation times. `latest_input_receipt_ist` identifies the last position packet available to a December forecast. Witness matching accepted fixes no older than 90 seconds at receipt, with no more than 120 seconds between consecutive fixes on a tracked run.

The October boarding model cut uses observed minutes. Its source builder accepts stop-to-stop intervals of at most 20 minutes plus 90 seconds of reporting delay, placing every retained observation before the earliest test request at 08:30. Atlas source fingerprints hash the concatenation of its sorted transit Python files. Raftaar is identified by its source commit. The forecast-ledger hash identifies the full normalized run from which each compact row was derived.

The original 54-request cohorts used random seed 617309, and the 36- and 18-request cohorts used seed 884592. Each selected frequent corridor came from one of the 100 most frequently scheduled patterns with at least 16 stops. The destination was four to nine stops along that same pattern. The general cases use the [route and city-point sampler](../tools/freeze_journey_holdout.py). Each CSV row preserves the exact coordinates and the SHA-256 digest of its preregistered request manifest.

The 231 successful December receipts contained 216 distinct provider feed timestamps. The last received snapshot carried a provider header of 07:31:57 IST. The 90-second freshness gate was applied to each vehicle’s own observation clock. Counts of eligible reports include repeated fixes within that limit.

## Observation horizon

Observation stopped at the last eligible packet. An unmatched pickup or exit stays unresolved even when the timetable suggests the bus should already have reached it. The last column counts unverified trips for which Atlas itself forecast the final platform after the last recorded packet. It can overlap the other columns. The ledger gives the cutoff and detailed status for each planner and request.

| December panel | Current Atlas requests | No eligible pickup witnessed on an outstanding leg | Observed pickup, same-run exit missing | Unverified, forecast exit beyond recording |
| --- | --- | --- | --- | --- |
| 06:05 original | 54 | 10 | 23 | 3 |
| 06:05 original live | 12 | 3 | 6 | 1 |
| 06:43 new requests | 18 | 3 | 9 | 2 |
| 06:43 new live | 18 | 4 | 8 | 2 |
