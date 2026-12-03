# Delhi Bus Atlas

Delhi Bus Atlas plans trips on Delhi’s existing bus routes, including the time you spend walking and waiting. Give it two places and a departure time. Atlas uses the city’s timetable, bus GPS and a street map to show which bus you can reach, whether a change is worth making and when you could arrive.

**[Run the latest planner](#run) · [Compare Atlas, Raftaar and Promon](docs/wait-comparison.md) · [Read the API guide](docs/api.md)**

Built by **Team IITBOYS** for Problem 1 of the Delhi Transport Stack Hackathon 2026. [Proposal](submission/01-proposal.pdf) · [Illustrated technical note](submission/02-technical-note.pdf) · [Validation report](submission/05-validation.pdf)

The December code is in this repository. The public demo and recording were made for the November competition. Each PDF opens with the December findings and keeps the original submission for reference. [Public demo](https://iitboys-delhi-bus-atlas.vercel.app/) · [69-second video](submission/03-demo-recut.mp4) · [Hosted API guide](https://iitboys-delhi-bus-atlas.vercel.app/api-guide)

## Why the boarding stop matters

At 6 a.m. near Karol Bagh, two stops were almost the same walk away. The earlier planner favoured the terminal because it predicted arrival at Super Bazar 20 seconds sooner. At Jhandewalan, a passenger could expect to board four minutes earlier. Atlas keeps the terminal first and shows Jhandewalan alongside it. GPS later tracked a 355 from Jhandewalan to Super Bazar about 42 minutes before the first suitable bus we could trace from the terminal.

We tried putting the shorter predicted wait first. Across 204 other searches, that change made five pickup estimates worse and one better. We kept the original recommendation. Passengers can now compare the waits and see other buses from the same stop. For each extra line, Atlas shows where to get off and how soon to board to match the original arrival time. [Results, including losses and missing GPS](docs/wait-comparison.md) · [How the ranking works](docs/technical-note.md#choosing-between-close-arrivals) · [Earlier Sheikh Sarai test](docs/nearby-stop-replay.md)

Earlier tests tracked which buses reached the pickup stop and how accurately each planner predicted the wait. [The original trips](docs/pickup-case-traces.md) · [How the search changed](docs/pickup-method.md) · [November results](docs/november-pickup-revision.md) · [Tests on separate dates](docs/holdout-fresh-results.md) · [Atlas times on Promon’s requests](docs/wait-comparison.md#atlas-on-promons-published-journeys)

## What a passenger sees

For an 8:45 a.m. departure from Rohini Sector 22 to Azadpur on 15 October, Atlas offered these two choices among its results. Both used the timetable for the ride estimates.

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
    walk --> search["Check direct buses and trips with one change"]
    timetable["Delhi timetable and service dates"] --> search
    history["Past GPS travel times and recent bus reports"] --> search
    sightings["Past bus sightings at each boarding platform"] --> search
    search --> result["Compare the full walk, wait and ride on the map or through the API"]
```

- **Getting to the bus.** An A* search follows OpenStreetMap streets, crossings and stairs to the correct side of the road. Atlas first checks platforms within a 1.1 km mapped walk of each end. When Recommended finds no bus, it can look up to 1.6 km and show the longer walk. An explicit walking limit takes priority. At a change it adds the walk between platforms and a 90-second allowance before checking the onward departure. [Walking method](docs/walking.md)
- **Estimating the ride.** Bus GPS gives typical travel times between consecutive stops in each direction, by two-hour window and weekday or weekend. Recent observations can adjust the estimate. Sparse observations draw on the route’s history or the timetable. November journeys use all 31 days of October history. October replays use only history available at the time. [Model and test dates](docs/october-eta-candidate.md)
- **Choosing what to board.** When several lines serve your boarding and exit stops, Atlas can show which ones to take and estimate the wait for the first to arrive. For a connection, it checks both boardings on the same historical day and allows time to change. Open a bus leg to see its eligible lines and how many days had GPS evidence. If a shorter walking search finds no journey, the recommended search can also show an option with a longer mapped walk. [Passenger directions and API fields](docs/api.md#when-the-passenger-can-take-whichever-bus-comes-first)
- **Showing uncertainty.** A bus stays available when GPS has yet to confirm its scheduled start. Atlas marks a start as confirmed once it has tracked that run from its first passenger stop to its second. A historical search can recreate an estimate. Checking what happened requires GPS recorded at the time. [Departure example](docs/november-departure-audit.md)

## What we tested

Raftaar still leads our paired test. Atlas sometimes wins by a wide margin, particularly when it finds more usable lines at the right stop. The largest remaining losses come when the two planners choose different boarding stops. [Read two examples and see where the evidence runs out](docs/wait-comparison.md#two-choices-that-made-a-large-difference)

| Question | Result |
| --- | --- |
| How did Atlas compare with Raftaar? | Atlas found bus journeys for 187 of 204 requests. Raftaar found 202. On 118 comparable pickups, Atlas missed by 10.99 minutes on average and Raftaar by 9.77. On 31 comparable finishes, the errors were 10.82 and 7.37 minutes. Walking was estimated. [Latest comparison](docs/wait-comparison.md) · [Every result](docs/wait-comparison.csv) |
| How close was the estimate for the next stop? | Across 5.94 million GPS-timed movements on 25–31 October, the timetable missed by 55 seconds on average. Atlas missed by 34 seconds. We trained it on 1–24 October and kept the seven test dates out of training. [October test](docs/october-eta-candidate.md) |
| Did we pick the first direct bus? | GPS identified the first line in 655 October cases. Atlas picked it in 114 cases (17.4%) using individual vehicle positions, up from 107. First-bus waits remain harder to predict. [First-bus test](docs/first-direct-bus.md) |
| How did Atlas compare with Google Maps? | We saved forecasts before departure and checked later bus sightings. GPS verified parts of the journeys. A rider would have to time the walks, boarding and final arrival to establish which forecast was closer door to door. [Journey comparisons](https://iitboys-delhi-bus-atlas.vercel.app/field-trials.html) |
| How did Atlas compare with Promon? | We ran Atlas on all 801 published requests. Promon found routes for more November searches and reported smaller October errors. The teams could verify different journeys. [Comparison and limits](docs/wait-comparison.md#atlas-on-promons-published-journeys) · [Atlas results](docs/promon-december.csv) |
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

`GET /journeys` accepts `from` and `to` as stop names, stop IDs or latitude/longitude pairs. `depart` is an ISO date and time. A time without an offset uses Delhi time. The API defaults to earliest arrival. Set `preference=balanced` for the order shown under **Recommended**.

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

The clearest opportunity in the December test is the choice of boarding platform. When the two planners chose different platforms, Atlas missed pickup by 15.45 minutes on average and Raftaar by 10.70. A useful next test is to compare several possible exits while choosing the boarding stop. At present, the extra exits appear after Atlas selects a direct recommendation. [How we measured the gap](docs/wait-comparison.md)

Pickup time is still the largest source of error in the November comparison. At Kirti Nagar, Atlas now offers five lines from its boarding stop. Raftaar found a different platform and a journey with two changes. Atlas could not map the walk to that platform and searches up to one change. Checking the missing pedestrian links and testing a second change would tell us how many such journeys passengers could actually use. Timed walks and boardings would also help check the full journey. [November results](docs/november-pickup-revision.md) · [Walking distances](docs/november-platform-walks.csv) · [Bus departure study](docs/november-departure-audit.md)

## Team and licence

Shubham Jain, Akhil Goyal and Keshav Gilra built Delhi Bus Atlas as **Team IITBOYS**. The team’s original code and documentation use the MIT License. Delhi transport data, map data and bundled libraries retain their own terms. The OpenStreetMap-derived walking network and map layer use ODbL 1.0. [MIT licence](LICENSE) · [Data sources, licences and credits](CREDITS.md)
