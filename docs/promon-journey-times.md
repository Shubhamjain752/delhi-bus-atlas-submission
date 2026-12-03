# Atlas journey times on Promon’s requests

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

For **ISBT Kashmiri Gate to Nehru Place at 08:30 IST on 17 November 2026**, revised Atlas’s first passenger-map suggestion was **69 min 11 sec**, arriving at **09:39:11**. Promon’s fastest suggestion was **82 min**, arriving at **09:52**, with an 85th-percentile arrival of 10:37. The 12 min 49 sec difference is between forecasts for different itineraries. No recorded passenger arrival or complete GPS outcome is available for this November request. [Promon’s dated input and forecast](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/README.md#api) · [Promon’s route screenshot](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/docs/img/planner.jpg)

| Option | Buses and transfer | Door-to-door estimate |
| --- | --- | ---: |
| Revised Atlas, first balanced suggestion | 221DOWN from Kashmere Gate Metro Gate 3 to Mori Gate Terminal, then 425UP to Nehru Place. Atlas offered 15 eligible first-leg lines, with 221DOWN as its representative. | 69 min 11 sec |
| Revised Atlas, fastest returned alternative | 425CLDOWN + 425CLUP | 64 min 43 sec |
| Baseline Atlas, first suggestion | 419UP to Central School (MCKR), then D-014DOWN | 62 min 53 sec |
| Promon, first suggestion | 214DOWN to Red Fort, then 425UP | 82 min |
| Promon, other displayed choices | 258SPLDOWN + 425UP, 120EDOWN + 425UP, 348UP + 425UP | 95, 105 and 112 min |

The revised first suggestion includes 8 min 58 sec of walking, 7 min 17 sec of waiting and 52 min 56 sec of riding. Both planners use 425UP on the final leg of their first suggestion and board it at different places. The five Atlas suggestions use other first legs or a direct 425UP. The reported times use the published coordinates, including the access and egress walks.

## What Atlas returned for all 801 requests

| Requests | Atlas version | Routes found | Median forecast | Direct / one transfer |
| --- | --- | ---: | ---: | ---: |
| 25–31 Oct | Revised | 524/600 | 78.4 min | 41 / 483 |
| 25–31 Oct | Baseline | 524/600 | 73.4 min | 32 / 492 |
| 17 Nov, 09:00 | Revised | 184/200 | 72.6 min | 16 / 168 |
| 17 Nov, 09:00 | Baseline | 184/200 | 68.7 min | 16 / 168 |
| 17 Nov, 09:00 | Promon’s published coverage study | 200/200 | 75.6 min | 71 / 129 |

Of 524 October requests with a route in both Atlas versions, the revision forecast an earlier arrival on 72, a later arrival on 213 and the same arrival on 239. The revision alone covered 0 requests and the baseline alone covered 0.

Of 184 November requests with a route in both Atlas versions, the revision forecast an earlier arrival on 34, a later arrival on 68 and the same arrival on 82. The revision alone covered 0 requests and the baseline alone covered 0.

Medians cover each planner’s returned itineraries. The revised ledger gives every dated request, platform, eligible line, walk/wait/ride breakdown, arrival, GPS outcome if available, and change from the baseline. The `pair` column starts at zero within each cohort. The `draw` column counts random draws from one, before exclusions. A negative change means an earlier prediction. A negative GPS error means the forecast was earlier than the simulated arrival midpoint. A blank duration means Atlas returned no complete bus itinerary under the selected passenger search. Both versions used the public map’s balanced preference. The fastest returned duration is a separate column. [Revised ledger](promon-journey-times.csv) · [Baseline ledger](promon-baseline-journey-times.csv)

The first three October requests illustrate how to read the ledgers.

| Request and departure (IST) | Revised Atlas | Baseline Atlas | Revised buses |
| --- | ---: | ---: | --- |
| Lok Vihar → Rama Krishna Ashram Marg, 25 Oct 15:57:31 | 55.1 min (16:52:35) | 58.9 min (16:56:24) | 957DOWN + 160DOWN |
| Chawla Stand Najafgarh → Daulat Pur Village /  DaulatPur, 25 Oct 12:11:13 | 34.2 min (12:45:26) | 34.2 min (12:45:26) | 845UP |
| Prithviraj Road Crossing → AIIMS Eye Center Trilok Puri, 30 Oct 09:28:58 | 115.1 min (11:24:03) | 106.8 min (11:15:47) | 521UP + 356DOWN |

## Accuracy on the October requests

| Evaluation | GPS-complete requests | Mean absolute error | Median absolute error | Median absolute % error | Within 10 min |
| --- | ---: | ---: | ---: | ---: | ---: |
| Revised Atlas, strict | 38/600 | 38.65 min | 16.84 min | 26.0% | 15/38 (39.5%) |
| Baseline Atlas, strict | 35/600 | 30.78 min | 19.11 min | 26.5% | 12/35 (34.3%) |
| Promon, own plan-ahead routes, v3 truth | 406/600 | 23.19 min | Unpublished | 16.1% | 43.6% |
| Promon, leaving now, v3 truth | 384/600 | 20.57 min | Unpublished | 13.6% | 48.2% |

On the **25 requests** with strict outcomes from both Atlas versions, mean absolute error was 27.64 min for the baseline and 27.36 min for the revision. Median absolute error was 14.99 and 14.52 min respectively. The revision had a smaller error on 2, an equal error on 20 and a larger error on 3. The simulated trip duration was identical on 22/25. A route change can also change which bus the GPS replay follows.

### First pickup, entire journey and connection deadlines

| Score on October cases | Baseline count | Revised count | Matched cases | Baseline MAE, matched | Revised MAE, matched | Revised closer / equal / farther |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First pickup, physical trace | 299 | 331 | 282 | 40.15 min | 31.12 min | 110 / 119 / 53 |
| Whole journey, physical trace | 35 | 38 | 25 | 27.64 min | 27.36 min | 2 / 20 / 3 |
| First pickup, connection deadlines enforced | 299 | 330 | 282 | 40.15 min | 31.12 min | 110 / 119 / 53 |
| Whole journey, connection deadlines enforced | 35 | 38 | 25 | 27.64 min | 27.36 min | 2 / 20 / 3 |

Across all independently scoreable physical first pickups, the baseline’s mean absolute error was 39.77 min (299/600) and the revision’s was 30.86 min (331/600). The matched rows above use only requests scoreable in both versions for that endpoint.

These are the largest changes in absolute error within each matched set. The last two columns show signed minutes. Negative means the prediction was early.

| Endpoint | Change in absolute error | Pair | Request | Baseline signed error | Revised signed error |
| --- | --- | ---: | --- | ---: | ---: |
| First pickup | Largest reduction | 402 | RK Puram Sec12 → Mother Dairy, 30 Oct 15:14:37 | -218.87 | -2.31 |
| First pickup | Largest increase | 200 | Manav Chowk → Kanjhawala Depot (Narela Road), 31 Oct 19:52:36 | -26.56 | -116.84 |
| Destination | Largest reduction | 300 | Upper Ridge Road → Sarita Vihar, 29 Oct 09:17:08 | -29.19 | -1.39 |
| Destination | Largest increase | 140 | Domestic Airport T-1 / Palam Airport → Thimiyan Park, 27 Oct 16:23:38 | -107.97 | -124.81 |

For seven October bus legs and two in the November coverage sample, revised Atlas told the passenger how late they could board and still make the connection. Of the seven October pickups, GPS could settle one. That bus came too late. The other six pickups remain uncertain. The baseline gave no per-line deadlines. Both ledgers retain the first witnessed bus. The deadline-adjusted scores count only pickups that could still make the displayed connection.

The compact frozen forecasts recorded eligible line IDs and chosen times. A separate native-response check recovered per-line deadlines only on the legs that could carry them. It verified the choice, route, platforms, component durations and bus clocks against the frozen record before using the deadlines. The ledgers include the pickup interval, signed pickup error, deadline verdict and deadline-adjusted errors for each request. [Boarding and deadline check](../tools/promon_boarding_checks.py)

**The Promon and Atlas absolute errors have different denominators.** The coordinate pairs and request clocks are the same. Each planner chooses its own buses, and each team uses different evidence to decide whether a trip can be scored. Both Atlas rows used history only. Promon’s leaving-now row additionally simulated vehicles visible at the issue clock. A matched accuracy ranking against Promon would require its per-request forecasts and outcomes. [Promon’s plan-ahead errors](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth/journey_replay_metrics.json) · [Promon’s leaving-now errors](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth/journey_replay_metrics_live.json)

Atlas follows the first unambiguous, eligible, GPS-witnessed bus after the modeled walk. A first pickup can be scored once the approach, readiness, order and branch are clear, even if the exit later goes missing. A whole-journey score additionally requires the same track at the alighting platform for every leg. It carries the arrival interval, modeled transfer walk and 90-second transfer allowance forward. It searches up to four hours and stops at the civil-day boundary. The arrival reference is the midpoint of the last observed exit interval plus the modeled final walk. Passenger boarding and actual walking time were unobserved. [Atlas passage index](../tools/index_journey_gps.py) · [Atlas first-bus scoring rules](../tools/score_heldout_journeys.py)

The scorer follows the permitted line and platform and checks the branch. A GPS match to the specific displayed timetable trip is not required. On a route where some buses turn short, the baseline can display a particular through trip even when its line cannot support a general first-available instruction. The revision can preserve that trip and separately evaluate eligible alternative lines that serve the exit. Allowing a later exit on the same tracked bus to retrospectively resolve an otherwise ambiguous branch gave 42 whole-journey completions for the baseline and 47 for the revision. The strict results above require branch eligibility at boarding. [Atlas routing source](../transit/boarding_history.py)

Promon uses fixes within 60 m as anchors, interpolates intermediate passages along the route, fills missing terminal stops when the same vehicle under the same route label comes within 200 m within 30 minutes, and bridges qualifying split trip IDs. Its journey scorer can interpolate a pickup or exit when a tracked run spans that stop sequence. It still reports first buses unseen in its three-hour boarding window or buses that could not be tracked to the exit. For the plan-ahead test it reports 12.0% without a bus in that window and 20.3% untracked. These rules and the chosen itineraries affect how many journeys can be checked. [Promon’s reconstruction method](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/docs/technical_note.md) · [Promon’s journey scorer](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/validate_journeys.py#L104-L117)

Promon models walking as 1.3 times straight-line distance at 4.5 km/h. Its GPS journey replay adds each modeled walk before looking for the next bus. Atlas uses its mapped pedestrian graph and the transfer allowance described above. The walking assumptions affect both the predicted journey duration and the bus a simulated passenger can catch. [Promon’s walking model](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/planner.py#L29-L35) · [Promon’s walk-and-board replay](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/validate_journeys.py#L251-L265)

| October outcome | Revised Atlas | Baseline Atlas |
| --- | ---: | ---: |
| Same bus missing at the alighting platform | 228 | 212 |
| No qualifying pickup witnessed inside the time window | 147 | 172 |
| No complete itinerary offered | 76 | 76 |
| First bus branch uncertain | 68 | 65 |
| Complete first-bus trace on every leg | 38 | 35 |
| Pickup seen without approach | 23 | 28 |
| Modeled platform arrival overlaps pickup interval | 11 | 7 |
| Order of first buses uncertain | 5 | 1 |
| Bus returned to boarding stop before the exit | 4 | 4 |

### Which 600 trips were these?

Promon’s seed-2026 generator draws GTFS stops in their original file order. It assigns dates and departure times to pairs 3–15 km apart and accepts the first 600 requests with a route candidate. Running its original candidate search on the official v32 topology took **1,570 raw draws**. Exactly **601** were within the distance range. Raw draw **877** had no candidate. Promon’s subsequent filtering always retains a direct option if present and can only remove a transfer in favour of an existing direct option. That makes acceptance reconstructible from the static search alone. Promon identifies the v32 feed and its 6,862 stops. The reconstruction assumes its original file used the distributed stop order, since its static GTFS archive checksum and accepted-case ledger are unavailable for a direct match. [Promon’s input data](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/docs/data.md) · [Request and acceptance rules](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/validate_journeys.py#L312-L351) · [Original candidate search](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/planner.py#L93-L187)

The request cohort is reproducible in order. The published aggregates do not identify which requests were in Promon’s separate **378** plan-ahead Google comparisons, **357** leaving-now comparisons or **89** comparisons where both planners’ own routes could be traced. Its 11.7-minute median absolute error applies to the 378 plan-ahead Google comparisons. Google was queried for matching weekdays and clock times in the week beginning 30 November. Promon excluded the individual forecast, outcome and Google response files. [Published Google comparison](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/results/google_compare_metrics.json) · [Excluded files](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/.gitignore)

### November searches without a complete itinerary

All rows below departed at 09:00 on 17 November. The baseline reported a search-limit warning in all 16 of its missing cases. Nine also offered a partial trip ending near the requested destination, and seven offered none. Where an exit platform shares the destination name, walking from that platform to the requested coordinate still needs a usable path. No baseline case offered nearby boarding-platform advice. These results measure planner coverage. Actual service on those requests remains unknown.

| Pair ID | Origin → destination | Baseline | Revised |
| ---: | --- | --- | --- |
| 6 | Bakhtawar Pur School → Haiderpur Metro Station | No complete route. Partial exit at Haiderpur Metro Station | No complete route. Partial exit at Haiderpur Metro Station |
| 26 | Gurugram (Rajiv Chowk) → RS Satsang Sec 23 Dwarka | No complete route | No complete route |
| 35 | Geeta Colony Road Crossing → Kalyan Puri X-ing | No complete route. Partial exit at Kalyan Puri X-ing / (Ghazipur Road) | No complete route. Partial exit at Kalyan Puri X-ing / (Ghazipur Road) |
| 47 | Noida Sector-53 Chowk → HasanPur Depot | No complete route | No complete route |
| 65 | PS Kamla Market / Vivekanand Marg Crossing → Rohini Sector-16 | No complete route. Partial exit at Sri Krishan Apartments /  Rohini Sec 16 | No complete route. Partial exit at Sri Krishan Apartments /  Rohini Sec 16 |
| 66 | Maidan Garhi Crossing (SDM Court) → Kalindi Kunj Metro Station | No complete route. Partial exit at Kalindi Kunj Metro Station | No complete route. Partial exit at Kalindi Kunj Metro Station |
| 83 | Ch Brahm Parkash Ayurvedic Hospital → Chhawla School | No complete route. Partial exit at Chhawla School | No complete route. Partial exit at Chhawla School |
| 86 | Rithala Depot → Meenakshi Garden | No complete route | No complete route |
| 96 | Rohini sec- 11 Pocket- A → Natthu Pura Crossing | No complete route | No complete route |
| 100 | Noida Sector-51 → Tahir Pur / DDA flats new seemapuri | No complete route. Partial exit at Tahir Pur / DDA flats new seemapuri | No complete route. Partial exit at Tahir Pur / DDA flats new seemapuri |
| 111 | IP College → Noida Sec 3 | No complete route | No complete route |
| 118 | Shakur Basti / Raja Park → Supreme Court | No complete route | No complete route |
| 122 | Dallu Pura → JESUS AND MARY COLLEGE | No complete route | No complete route |
| 123 | East of Kailash C Block → ShakarpurPur X-ing / Nirman Vihar X-ing Metro Station | No complete route. Partial exit at Radhu Palace | No complete route. Partial exit at Shakarpur Crossing |
| 137 | Ravindra Nagar → Malcha marg Xing | No complete route. Partial exit at Railway Colony (Sardar Patel Marg) | No complete route. Partial exit at Railway Colony (Sardar Patel Marg) |
| 199 | Pandav Nagar → Vasant Vihar Poorvi Marg | No complete route. Partial exit at R K Puram Sec-5 / Poorvi Marg RK Puram Sec 5 | No complete route. Partial exit at R K Puram Sec-5 / Poorvi Marg RK Puram Sec 5 |

The November coverage panel came from a separate seed-7 experiment. It kept every one of its first 200 distance-qualified draws, including queries with no result. Promon’s published coverage figure comes from an early version of its planner. Its sample selection and original stop-order logic were unchanged in the later checkout. [Coverage generator](https://github.com/aoi01/transport-stack-hackathon-2026/blob/7bf81e2515930de00d97e2205192be6000e0c038/src/tsh/validate_planner.py) · [Original coverage measure](https://github.com/aoi01/transport-stack-hackathon-2026/blob/9568d2a/results/planner_coverage.json)

## Forecast inputs and reproduction

The baseline used Atlas commit `bee140a9cbfab3165c9259d44bfb020c29548451`. The revised run used the 17 routing modules in local commit `33243dd`. Its SHA-256 digest of the sorted per-file SHA-256 manifest (compact JSON) is `da77398a66666a2dfc58c9e7e5b5a2664a18c47f53b07000665b87ef31654382`. This evaluation was performed locally. Both versions used the same Atlas assets, an issue clock equal to the requested departure and at most one transfer. The balanced search allows 1.1 km on foot at each end and retries with up to 1.6 km if it finds no ordinary option. Each cohort was frozen before scoring that version’s selected itineraries. [Sources, assets, GPS index and ledger hashes](promon-forecast-inputs.json)

The October forecasts use the shipped earlier ride-time fits, 12–13 October for weekdays and 10–11 October for weekends. Boarding history is restricted to 1–24 October. November queries can use the full previous October. Neither forecast uses held-out vehicle observations or live positions. Both are retrospective searches on the same pedestrian map, including the base graph dated 1 November and access supplements dated 23–24 November. The pedestrian network as it stood on each departure date is unverified. These October dates appeared in earlier Atlas studies, and the baseline’s aggregate score was available before this final revision was evaluated. [Ride-time date selection](../transit/eta.py) · [Boarding history](../transit/boarding_history.py) · [Base graph](../data/walk-meta.json) · [Crossing metadata](../data/walk-crossings.json) · [Previous Atlas evaluation](passenger-replay.md)

From the desired Atlas source and data checkout, these commands repeat the 801 cases, the October GPS score, and the demo’s five returned suggestions. The request reader uses only the input columns. The checkpoint retains complete forecast rows and verifies source, asset and case hashes before resuming. The scorer requires seven dated GPS passage indexes rebuilt from the official archive. [Passage rebuild instructions](passenger-replay.md)

```sh
python tools/promon_journey_times.py --checkpoint --requests docs/promon-journey-times.csv --output atlas-forecasts.jsonl
python tools/promon_journey_times.py --score-ledger atlas-forecasts.jsonl --passages study/passages --output atlas-outcomes.jsonl
python tools/promon_boarding_checks.py --ledgers atlas-forecasts.jsonl --outcomes atlas-outcomes.jsonl --diagnose-november --output atlas-boarding-checks.jsonl
python tools/promon_journey_times.py --demo-only --output demo-options.jsonl
```

For an independent input reconstruction, use the original official GTFS v32 archive and Promon checkout `7bf81e2515930de00d97e2205192be6000e0c038` with its Python imports available. This only uses Promon’s static search.

```sh
python tools/promon_cases.py --promon /path/to/promon --gtfs delhi_buses_static_gtfs_v1.zip --output october.json --audit selection.json
python tools/promon_journey_times.py --october-manifest october.json --output october-forecasts.jsonl
python tools/promon_journey_times.py --output november-forecasts.jsonl
```
