# Delhi Bus Atlas

Delhi Bus Atlas plans trips on Delhi’s existing bus routes, including the time you spend walking and waiting. Give it two places and a departure time. Atlas uses the city’s timetable, bus GPS and a street map to show which bus you can reach, whether a change is worth making and when you could arrive.

**[Plan a journey](https://iitboys-delhi-bus-atlas.vercel.app/) · [Latest comparison with Raftaar and Promon](docs/transfer-risk.md) · [Run locally](#run) · [API guide](docs/api.md)**

Built by **Team IITBOYS** for Problem 1 of the Delhi Transport Stack Hackathon 2026. [Proposal](submission/01-proposal.pdf) · [Illustrated technical note](submission/02-technical-note.pdf) · [Validation report](submission/05-validation.pdf)

The [69-second video](submission/03-demo-recut.mp4) and PDFs document the competition entry and earlier tests. The planner has changed since then. The [current technical note](docs/technical-note.md) explains how it works today.

## Will I have time to change buses?

Near Pitam Pura, the old planner suggested taking the 971 and changing to the 761. On seven of the 16 weekdays we could check, the first ride would have left too little time for that change. Atlas now suggests walking about ten minutes to take the 761 directly. You can still see the two-bus option.

Atlas checks each change against earlier weekdays or weekends. It considers how often you could reach the next stop in time and how long you might wait if you arrived late. Open a journey to see the counts and try a later departure. Choose **Earliest arrival** to sort by the times shown.

On 168 new searches the first choice changed 14 times. We could check the timing of the first change for both versions on 27 journeys. The number that looked too late fell from 13 to 11. In both improved cases the next bus took longer to appear. Of the 11 remaining misses, eight could be explained by the wait for the first bus alone. Actual boarding and walking times remain unknown.

[How the ranking works](docs/technical-note.md) · [What the API returns](docs/api.md#will-i-reach-the-next-stop-in-time) · [Results for the four earlier misses and 168 new searches](docs/transfer-risk.md)

## Earlier work on walking and replacement buses

Atlas now includes a walking time when the street map has a gap. For example, it allows about five minutes for a stop 300 metres away in a straight line. The journey carries a warning because a crossing or entrance may be missing. You can ask for mapped walks only.

If the first bus usually arrives too late to make a change, Atlas looks for another connection and recalculates the arrival. Open the directions to compare the earlier and later options. If it cannot find another connection, it tells you which bus you must catch for the times to work.

In the first test, Atlas found 45 more bus journeys across 288 searches. We also found a case where the first recommendation depended on a bus that usually came much later. Atlas now considers that wait and the time a backup would take before choosing which journey to show first.

On a separate 112 searches, GPS could check the first pickup for all three planners on 38. The average error was 17.1 minutes for Atlas, 20.9 for Raftaar and 21.9 for our reconstruction of Promon. Only six complete journeys could be compared across all three. We still cannot show that passengers miss fewer changes.

[Both tests and the individual trips](docs/connection-study.md) · [Walking checks](docs/walking.md) · [How Atlas handles a missed change](docs/api.md#when-the-next-bus-looks-hard-to-catch)

Already at the change and the bus has gone? Tap **Missed this bus? Find another** in the directions. Atlas keeps your destination and searches from that stop.

## Earlier work on waiting times

At Prem Bari Pul, waiting for the 159 looked like a good choice on paper. The next 159 we could trace came about 44 minutes after the search. Several other buses could get the passenger to Wazirpur Depot, where they could change. GPS showed one of those buses after about four minutes. Atlas now shows that option first for this trip.

When several buses serve the same stops, Atlas compares the extra time on board with the wait a passenger could avoid. It also shows when a suitable line usually appeared on similar days.

An overnight search exposed a different problem. Atlas stopped checking history too soon to see morning service. It now looks up to eight hours ahead and shows when the first bus usually appeared. A much earlier timetable departure stays visible as a possibility.

We tested the final pickup forecast on 108 new searches. GPS could check all three planners on 36. Atlas averaged about 13 minutes of error, Raftaar 15 and a local reconstruction of Promon 17. Raftaar was closer on average when both planners chose the same stop. Both rivals found more journeys. Only four trips could be traced through the final bus for all three.

[Where each planner did better](docs/first-bus-comparison.md) · [What the first pickup time means](docs/api.md#other-buses-from-the-same-stop) · [The 16 walking gaps](docs/first-bus-walks.csv)

## Earlier work on choosing a boarding stop

At Uttam Nagar, the timetable suggested the 740 would come in a few minutes. GPS rarely showed it there at that hour. Other buses from the same stop appeared much more regularly. Atlas now recommends a group of those buses for this trip. You can still see the 740 and why the wait is uncertain.

The planner also looks farther along the street. Use **Walk at each end** to choose your limit. Atlas checks both ends before it ranks the journeys. Choose **Earliest arrival** to see the quickest forecast first.

On 168 new searches, GPS could check 103 first pickups, up from 90. On the 89 we could compare directly, average pickup error fell from 23.4 to 22.1 minutes. Raftaar still did better on the shared searches with that planner. [See where the changes helped and where they failed](docs/boarding-stop-comparison.md).

## Try a trip that the original planner missed

[Open the map near Akshardham](https://iitboys-delhi-bus-atlas.vercel.app/?example=akshardham). The passenger leaves at 1:02 p.m. on 31 October and wants to get near National Stadium. The original planner came back empty. The link fills in the places and time so you can compare the routes Atlas finds today.

Try limiting the search to one bus change. Then allow two or three and see whether the extra change saves enough time to be worthwhile. [How Atlas checks each connection](docs/bus-changes.md)

For a longer example, [travel from near Vigyan Bhawan to Ghitorni](https://iitboys-delhi-bus-atlas.vercel.app/?example=ghitorni). With estimated walks, Atlas can suggest one change. Switch off estimated walks and search again to see why the mapped route takes three changes. Both examples show forecasts. The GPS records could not establish a passenger’s arrival time.

When the map has a gap, Atlas includes a rough walking time by default. Check the crossing before you rely on it. If you prefer to see only complete mapped walks, turn off the estimate before searching. [How Atlas estimates a missing walk](docs/walking.md)

## Which stop should I walk to?

The nearest stop can leave you waiting for one particular bus. A stop a little farther away may give you several ways home. Atlas compares the full journey from each platform. It can now recommend taking whichever suitable bus comes first, even when those buses drop you at different stops.

For example, from Vishwa Vidyalaya Metro Station towards Shakti Nagar, you can take the 144UP to Shakti Nagar or the 108UP to Shakti Nagar Nangia Park and walk about six minutes. Select the bus you board to see the right exit and walking directions. [Try the example in the API](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.695213%2C77.214096&to=28.682082%2C77.197945&depart=2026-10-26T08%3A35&preference=balanced&limit=5) · [How the search works](docs/technical-note.md#choosing-a-platform-and-an-exit-together)

### What led us to change the search

At 6 a.m. near Karol Bagh, two stops were almost the same walk away. The earlier planner favoured the terminal because it predicted arrival at Super Bazar 20 seconds sooner. At Jhandewalan, a passenger could expect to board four minutes earlier. That version kept the terminal first and showed Jhandewalan alongside it. GPS later tracked a 355 from Jhandewalan to Super Bazar about 42 minutes before the first suitable bus we could trace from the terminal.

We tried putting the shorter predicted wait first. Across 204 other searches, that change made five pickup estimates worse and one better. In that experiment we kept the original recommendation. Passengers can now compare the waits and see other buses from the same stop. For each extra line, Atlas shows where to get off and how soon to board to match the original arrival time. [Results, including losses and missing GPS](docs/wait-comparison.md) · [How the ranking works](docs/technical-note.md#choosing-between-close-arrivals) · [Earlier Sheikh Sarai test](docs/nearby-stop-replay.md)

Earlier tests tracked which buses reached the pickup stop and how accurately each planner predicted the wait. [The original trips](docs/pickup-case-traces.md) · [How the search changed](docs/pickup-method.md) · [November results](docs/november-pickup-revision.md) · [Tests on separate dates](docs/holdout-fresh-results.md) · [Atlas times on Promon’s requests](docs/wait-comparison.md#atlas-on-promons-published-journeys)

## What a passenger sees

In the November demo we searched for an 8:45 a.m. departure from Rohini Sector 22 to Azadpur on 15 October. The version in the video offered these two choices among its results. Both used the timetable for the ride estimates.

| Journey | Total walking | Estimated arrival |
| --- | ---: | ---: |
| Stay on the 102DOWN | 5 min | 9:58 a.m. |
| Take the 972UP and change to the 761UP at Mangol Pur | 17 min | Just before 9:55 a.m. |

**Recommended** puts the direct bus first. It saves 12 minutes on foot and arrives about three minutes later. A substantially longer walk can rank first if it saves at least 10% of the whole trip. Choose **Earliest arrival** if getting there soonest matters more. The map shows three routes when available and up to two more under **More options**. [How routes are ranked](docs/vivek-vihar-route-check.md)

[![Atlas map showing the direct 102DOWN from Rohini Sector 22 to Azadpur and an estimated arrival of 9:58 a.m.](docs/rohini-journey.png)](submission/03-demo-recut.mp4)

## How Atlas plans a journey

```mermaid
flowchart TD
    request["Two places and a departure time"] --> walk["Find reachable platforms on the walking map"]
    walk --> search["Check direct buses and up to three changes"]
    timetable["Delhi timetable and service dates"] --> search
    history["Past GPS travel times and recent bus reports"] --> search
    sightings["Past bus sightings at each boarding platform"] --> search
    search --> exits["Compare each usable line with its own exit and walk"]
    exits --> result["Compare complete journeys on the map or through the API"]
```

- **Getting to the bus.** Atlas looks for a mapped walk first. It labels any walk that relies on a distance estimate. Each change allows a walk of up to 400 m and another 90 seconds to board. [How the search works](docs/bus-changes.md)
- **Estimating the ride.** Bus GPS gives typical travel times between consecutive stops in each direction, by two-hour window and weekday or weekend. Recent observations can adjust the estimate. Sparse observations draw on the route’s history or the timetable. November journeys use all 31 days of October history. October replays use only history available at the time. [Model and test dates](docs/october-eta-candidate.md)
- **Choosing what to board.** When several lines can work, Atlas can show which ones to take and estimate the wait for the first to arrive. Where enough past trips are available, it checks all the connections on the same historical days and allows time to change. Open a bus leg to see the eligible lines and how many days had GPS evidence. [Passenger directions and API fields](docs/api.md#when-the-passenger-can-take-whichever-bus-comes-first)
- **Showing uncertainty.** A bus stays available when GPS has yet to confirm its scheduled start. Atlas marks a start as confirmed once it has tracked that run from its first passenger stop to its second. A historical search can recreate an estimate. Checking what happened requires GPS recorded at the time. [Departure example](docs/november-departure-audit.md)

## What we tested

We saved each planner’s first choice for 192 new pairs of places before checking the recorded buses. The revised Atlas kept all 145 searches the old version could answer and found 16 more. In 13 of those 16, the passenger would need two or three changes.

| On the same 192 searches | Previous Atlas | Current Atlas | Raftaar |
| --- | ---: | ---: | ---: |
| Complete bus plan offered | 145 | 161 | 190 |
| GPS supported the first pickup | 93 | 104 | 130 |
| GPS supported every ride in the simulation | 23 | 23 | 30 |

Raftaar estimates walking distance. Atlas normally needs a mapped route. Allowing estimates raised Atlas’s total to 163. Nobody timed the walks. We could check the first pickup on 24 of the 37 Atlas recommendations with two or three changes. The records were too incomplete to check every ride on any of those 37.

[Full results and individual trips](docs/december-comparison.md) · [Why pickup times differ](docs/december-pickups.md) · [How much the GPS rules matter](docs/inferred-finishes.md) · [Earlier 216 searches](docs/joint-comparison.md)

| Question | Result |
| --- | --- |
| Whose estimate was closer? | On 86 pickups we could check for both planners, Atlas missed by 19.6 minutes on average and Raftaar by 15.6. On 15 comparable simulated finishes the errors were 13.2 and 10.6 minutes. Fourteen arrival ranges overlapped. The only clear finish difference came from the assumed final walk. [Every result](docs/december-cases.csv) |
| How close was the estimate for the next stop? | Across 5.94 million GPS-timed movements on 25–31 October, the timetable missed by 55 seconds on average. Atlas missed by 34 seconds. We trained it on 1–24 October and kept the seven test dates out of training. [October test](docs/october-eta-candidate.md) |
| Did we pick the first direct bus? | GPS identified the first line in 655 October cases. Atlas picked it in 114 cases (17.4%) using individual vehicle positions, up from 107. First-bus waits remain harder to predict. [First-bus test](docs/first-direct-bus.md) |
| How did Atlas compare with Google Maps? | We saved forecasts before departure and checked later bus sightings. GPS verified parts of the journeys. A rider would have to time the walks, boarding and final arrival to establish which forecast was closer door to door. [Journey comparisons](https://iitboys-delhi-bus-atlas.vercel.app/field-trials.html) |
| Why did Promon score 406 trips when Atlas could follow only 38? | Promon selected requests it could answer, chose different buses and reconstructed more missing stop times. Broader rules gave 95 finishes on those same Atlas plans. On the 600 reconstructed requests, revised Atlas gave 588 plans and 41 finishes under the original rules. [Estimating missing stop times](docs/inferred-finishes.md) gave 95 under broader rules. [How the counts add up](docs/promon-verification-audit.md) · [Revised Atlas results](docs/promon-recheck.md) |
| Has Atlas improved? | Against our earlier December baseline, pickup error fell from 40.54 to 30.91 minutes on 280 matched searches. On 23 matched finishes the error rose from 25.06 to 27.52 minutes. [Progress and regressions](docs/wait-comparison.md#did-atlas-itself-improve-on-the-longer-journeys) |

<a id="run"></a>

## Run the Delhi planner

Download or clone this repository and install **Python 3.12**. The only separate data download needed to run the planner is the official **Delhi Buses: GTFS Static Data** timetable (v32, 6,862 stop IDs). Keep it zipped and save it as `delhi_buses_static_gtfs_v1.zip` next to `run.py`. Keep the supplied `data/` folder in place. It contains the prepared walking map and travel-time models. [Official timetable download page](https://delhi.transportstack.in/data-services/datadetails/1)

From the repository root, run the commands for your system.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --offline
```

**macOS or Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --offline
```

The first launch builds a local timetable index. Once the server is ready, open the [local map](http://127.0.0.1:8765/) or [local API guide](http://127.0.0.1:8765/api-guide). Offline mode uses the supplied models and needs no API key. Omit `--offline` to enable feed updates. The community feed can supply positions. The optional official feed requires `DELHI_GTFS_RT_KEY`. [Data and setup details](AGENTS.md)

## Use the API

`GET /journeys` accepts `from` and `to` as stop names, stop IDs or latitude/longitude pairs. `depart` is an ISO date and time. A time without an offset uses Delhi time. The API defaults to earliest arrival. Set `preference=balanced` for the order shown under **Recommended**. Use `max_transfers=0` for direct buses. The default is 3. Set `allow_estimated_walks=false` for mapped journeys only.

```text
GET /journeys?from=28.71815,77.06380&to=28.70700,77.17890&depart=2026-10-15T08:45&preference=balanced&limit=3
```

Each entry in `journeys` gives `arrival`, the legs and their stops, and walking, waiting and riding times in seconds. For the direct bus above, 317 seconds walking + 816 waiting + 3,256 riding = 4,389 seconds door to door. [Open this JSON response](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.71815,77.06380&to=28.70700,77.17890&depart=2026-10-15T08:45&preference=balanced&limit=3)

Use `GET /stops?q=AIIMS` to find a platform, `GET /arrivals?stop=2839&route=1882` for a route-specific prediction and `GET /status` for model and feed information. [API reference](docs/api.md) · [OpenAPI schema](docs/openapi.json)

## Build and maintain

| Part | Implementation |
| --- | --- |
| Timetable and routing | Python reads the official schedule into SQLite. The router checks stop order, service dates, walks and transfers. [Router](transit/router.py) |
| Passenger waits | A compressed October history records when suitable lines passed each platform. Atlas compares the predicted wait, longer waits on similar days and variation in finish times when two options are close. [Waiting model](transit/boarding_history.py) · [Study code](tools/replay_wait_comparison.py) |
| Walking and bus times | NumPy and SciPy support the walking network and spatial lookup. Separate weekday and weekend model files supply historical ride times. [Walking search](transit/walking.py) · [Time estimates](transit/eta.py) · [Live GPS](transit/live.py) |
| Map and API | Leaflet and JavaScript display the journey. FastAPI, Pydantic and Uvicorn serve the local app. Vercel hosts the public planner with its prepared data. [Web client](web/app.js) · [API implementation](transit/api.py) |

To check the router, run `python -m unittest discover -s tests -p test_router.py -v` with the virtual environment’s Python. For the wider suite and model rebuild, see the [contributor guide](AGENTS.md) and [October rebuild instructions](docs/october-eta-candidate.md#reproduce-the-experiment).

## What to improve

The biggest timing misses came when Atlas sent the passenger to wait for a small set of buses and the first one we could trace appeared much later. A useful next test is whether a slightly longer walk to a stop with several frequent lines reduces that risk. A gap in tracking can look like a gap in service. Dispatch records and timed passenger journeys would help tell them apart. [Where the estimates went wrong](docs/december-pickups.md)

A useful next test is to send riders along the disputed walks and time their changes. That would tell us which missing links to map, how often a 90-second allowance works, and whether an earlier predicted arrival really saves time. [Bus departure study](docs/november-departure-audit.md) · [What the GPS checks can establish](docs/promon-verification-audit.md)

## Team and licence

Shubham Jain, Akhil Goyal and Keshav Gilra built Delhi Bus Atlas as **Team IITBOYS**. The team’s original code and documentation use the MIT License. Delhi transport data, map data and bundled libraries retain their own terms. The OpenStreetMap-derived walking network and map layer use ODbL 1.0. [MIT licence](LICENSE) · [Data sources, licences and credits](CREDITS.md)
