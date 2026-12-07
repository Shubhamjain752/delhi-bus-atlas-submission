# What happened to the 15 journeys Raftaar found?

A bus stop can be 200 metres away across a railway. The useful question is how to get to that side of the tracks. Raftaar estimates a walking time from the distance. Atlas looks for a route along mapped streets and crossings. An incomplete map can make Atlas miss a usable bus. A distance estimate can make a bus look reachable when the walk takes much longer.

In an [earlier test](joint-comparison.md), Raftaar returned a plan on 21 requests where Atlas had none. Six of its plans needed two changes. The other 15 fit within the old limit of one change. We used these 21 to understand the misses. We measured performance separately on [192 new pairs](december-comparison.md).

## Was the bus service missing?

We ran Atlas on the same requests, with the same buses and timing model, but assumed that **every nearby pair of points could be joined on foot**. We used Raftaar’s multiplier of 1.3 times straight-line distance, kept Atlas’s walking speed and limits, and allowed just one change. Atlas found bus combinations for all 15. They could use different stops and lines. This deliberately unrealistic test helps identify the problem. It would make a poor set of walking directions. [Code](../tools/walk_assumption_check.py) · [Results for one and three changes](walk-assumption-check.csv)

Raftaar’s exact choices across those 15 had 23 walks that the original map could not connect and three changes beyond our old 220 m allowance. Checking a second street near each pin recovered two actual mapped walks. The longer transfer allowance also admitted a 374 m change. Other gaps remain on the same trips. **None of the 15 original sets of platforms has every walk mapped within the new limits.** [Inspect the individual walks](walking.md#why-the-planners-disagreed-on-15-journeys)

## Can a passenger still get there using different stops?

Yes in some cases. On 28 October, for example, the map now connects Shivaji Stadium Terminal to the destination. That lets Atlas offer the 427UP and 522BUP via Pushp Vihar. The last walk is 113 m, including a short estimated approach from the street to the pin.

* With mapped walks required, Atlas now gives **2 of the 15** a complete journey.
* With **Include walks missing from the map** selected, Atlas offers **8 of the 15**. Six additional trips rely on unverified access. A warning identifies the missing walk. This setting can also change the suggested buses.
* For the remaining 13 in the normal search, Atlas shows the part it can plan. Three have a journey to a nearby exit with the final walk left open. Ten have a service between stops, with both outside walks left to the passenger. These suggestions receive no credit as complete journeys.

The last column shows a separate suggestion when normal directions are unavailable. “Final walk unknown” means Atlas got as far as the last bus stop. “Stops only” means the passenger must arrange access at both ends. The app can open either missing walk in Google Maps if the passenger chooses to share those two points. A second map can also be incomplete.

## The 15 requests that needed at most one change in Raftaar

Each date opens the normal search in the public API. Each column shows the first bus sequence. A dash means there was no suggestion in that category. The same printed bus number can cover different runs or endpoints. The [request list](december-requests.csv) gives the coordinates and departure times.

| Request | Raftaar | Atlas with mapped walks | Atlas allowing estimates | Incomplete suggestion in normal search |
| --- | --- | --- | --- | --- |
| [28 Oct · 38](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.542039%2C77.243335&to=28.633326%2C77.214546&depart=2026-10-28T12%3A32%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 764DOWN → 522UP | 427UP → 522BUP | 427UP → 522BUP | — |
| [28 Oct · 44](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.711875%2C77.229191&to=28.660813%2C77.320832&depart=2026-10-28T12%3A38%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 212UP → 33UP | — | — | Stops only · 971ADOWN → OMS(+)UP |
| [28 Oct · 47](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.656746%2C77.126563&to=28.562815%2C77.070912&depart=2026-10-28T12%3A41%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 801-IND-IGIUP | — | D-6603DOWN → 911DOWN → 772UP | Stops only · 801-IND-IGIUP |
| [28 Oct · 48](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.593852%2C77.163793&to=28.629442%2C77.306360&depart=2026-10-28T12%3A30%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 740EXTDOWN | — | — | Stops only · 711AUP → 534DOWN |
| [28 Oct · 52](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.547540%2C77.201699&to=28.460052%2C77.185003&depart=2026-10-28T12%3A34%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 505UP → 523UP | — | — | Final walk unknown · 519UP → 523UP |
| [30 Oct · 36](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.805497%2C76.965421&to=28.732103%2C77.035781&depart=2026-10-30T18%3A00%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 114ADOWN | — | 114AUP → 114ADOWN | Stops only · 114ADOWN |
| [30 Oct · 45](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.658460%2C77.128082&to=28.699037%2C77.216253&depart=2026-10-30T18%3A09%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 861AUP → 971DOWN | — | TMS(+)UP → TMS(+)UP | Stops only · 442DOWN → 259UP |
| [31 Oct · 39](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.706393%2C77.275515&to=28.693996%2C77.314963&depart=2026-10-31T00%3A33%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 0OMS(+)(NS)UP | 212UP → YMS(-)DOWN | 212UP → YMS(-)DOWN | — |
| [31 Oct · 41](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.591983%2C77.259626&to=28.526772%2C77.250972&depart=2026-10-31T13%3A05%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | OMS(+)UP → 429UP | — | 243DOWN → D-8801DOWN | Stops only · OMS(+)UP → 463UP |
| [31 Oct · 42](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.589004%2C77.233803&to=28.579429%2C77.189477&depart=2026-10-31T00%3A36%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 522UP → D-034UP | — | — | Stops only · 623UP → 604DOWN |
| [31 Oct · 43](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.619383%2C77.136190&to=28.585654%2C77.212814&depart=2026-10-31T13%3A07%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 611ADOWN → 794DOWN | — | — | Stops only · 448UP → 794DOWN |
| [03 Dec · 37](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.780646%2C77.021745&to=28.713665%2C77.003203&depart=2026-12-03T06%3A11%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 741STLUP → 947STL-RHN-1UP | — | 171STLUP → NARELA A-9 TERMINAL TO BAHADURGARH UP | Stops only · NARELA A-9 TERMINAL TO BAHADURGARH UP |
| [03 Dec · 45](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.611513%2C77.283466&to=28.678564%2C77.208697&depart=2026-12-03T06%3A19%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 309DOWN → 100EXTUP | — | — | Final walk unknown · 443DOWN → 309DOWN → 19UP |
| [03 Dec · 48](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.670916%2C77.180354&to=28.689013%2C77.222478&depart=2026-12-03T06%3A10%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 234UP → 901DOWN | — | 234UP → 901DOWN | Final walk unknown · 247DOWN → 901UP |
| [03 Dec · 53](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.662401%2C77.205372&to=28.673009%2C77.118156&depart=2026-12-03T06%3A15%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 236UP | — | — | Stops only · 219UP |

## The six requests that needed two changes in Raftaar

Atlas now maps the whole trip in two cases. On [31 October, case 50](https://iitboys-delhi-bus-atlas.vercel.app/?example=akshardham), it uses the 469DOWN, 359DOWN and 418AUP. For case 45 on the same day it found a different journey needing only one change. Three other requests have suggestions between stops. On 3 December, case 41, Raftaar allowed about 33 minutes to get to Yamuna Bridge East Check Post. Atlas found no option within its limits.

| Request | Raftaar | Atlas with mapped walks | Atlas allowing estimates | Incomplete suggestion in normal search |
| --- | --- | --- | --- | --- |
| [28 Oct · 46](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.535892%2C77.252787&to=28.609035%2C77.350008&depart=2026-10-28T12%3A40%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 311AUP → 33UP → 492UP | — | — | Stops only · 243UP → 392BUP |
| [30 Oct · 40](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.741011%2C77.103108&to=28.640100%2C77.012254&depart=2026-10-30T18%3A04%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 165ADOWN → MC715DOWN → 978UP | — | — | Stops only · 116DOWN → 254UP → 923UP |
| [31 Oct · 45](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.584172%2C77.223573&to=28.697775%2C77.222053&depart=2026-10-31T00%3A39%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 588UP → 502DOWN → 261UP | 588UP → TMS(+)UP | 588UP → TMS(+)UP | — |
| [31 Oct · 50](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.611527%2C77.280685&to=28.609146%2C77.240731&depart=2026-10-31T13%3A02%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 469DOWN → 359DOWN → D-006UP | 469DOWN → 359DOWN → 418AUP | 469DOWN → 359DOWN → 418AUP | — |
| [31 Oct · 51](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.589807%2C77.156040&to=28.519076%2C77.201560&depart=2026-10-31T00%3A33%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | NS-AIRPORT-EXP-04DOWN → 604UP → 434DOWN | — | — | Stops only · OMS(-)DOWN → 611ADOWN → 522BDOWN |
| [03 Dec · 41](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.539113%2C77.332606&to=28.679144%2C77.306847&depart=2026-12-03T06%3A15%3A00%2B05%3A30&limit=5&preference=balanced&max_transfers=3) | 8DOWN → 473DOWN → 221DOWN | — | — | — |

The [frozen comparison](december-comparison.md) used an 800 m radius for incomplete stop suggestions. We then tried up to 1.1 km when that search returned nothing. This gave two additional stop suggestions, 28 October case 46 and 31 October case 42. The table includes both. This follow-up changed no complete journey and contributes nothing to the fresh score. The [road-side experiment](walking-surface-audit.md) explains why we left further shortcuts out.

To repeat the distance experiment, run `python tools/walk_assumption_check.py --output check.csv`. The experiment never feeds the public planner. To inspect Raftaar’s assumptions, see its [journey search](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/journeys.py) and [transfer builder](https://github.com/gyanps/raftaar/blob/46acff687c4e3da8068da7354db809bb56bdaf30/raftaar/planner/build.py).

To compare a running copy with the saved first choices, run `python tools/check_published_routes.py http://127.0.0.1:8765`. It submits these 21 historical searches twice, with missing walks excluded and then allowed. It checks the buses, stops, times and walk warnings. It never sends the points to Google Maps.
