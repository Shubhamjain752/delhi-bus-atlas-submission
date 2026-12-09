# Working on Delhi Bus Atlas

## Where to begin

For connection risk, start with [the comparison](docs/transfer-risk.md), [the ranking code](transit/transfer_risk.py) and [the study tool](tools/transfer_risk_study.py). Keep the four diagnostic cases separate from the reserved trips. Compare recommendations on the same dates, count missing observations separately and distinguish reaching a platform by a deadline from actual boarding. Run the transfer risk browser check against the deployment package and the public URL.

For the December planner, start with [the transfer search](docs/bus-changes.md), [how Atlas compares stops](docs/technical-note.md#choosing-a-platform-and-an-exit-together) and [the latest comparison](docs/december-comparison.md). The video and original field forecasts describe the November competition build.

When changing the number of buses or the walking map, check `transit/changes.py`, `transit/transfer_index.py` and `tests/test_multi_change.py`. Run `python tools/build_transfer_index.py` after a walking change. Keep each directed transfer walk, the 90-second allowance and the service date through every round. Never score a nearby stop example as a full journey. Keep distance estimates separate from mapped walks and GPS inference separate from sightings. The [Promon audit](docs/promon-verification-audit.md) shows why these choices matter.

For a release, run `python tools/verify_december_panel.py` against the published tables. With Playwright and Chromium installed, run `python tools/check_changes_browser.py http://127.0.0.1:8765` from the repository root. Repeat against the public URL. The check covers the API guide, two and three changes, walking gaps, the 502UP replay, phone and desktop widths and all three PDFs. It intercepts the Google Maps buttons so no location is sent to Google. The [earlier misses](docs/known-walks.md) are regression examples. Select different trips before measuring the effect of another change.

When changing boarding advice, check `transit/joint.py`, `transit/boarding_history.py` and `tests/test_joint.py`. A line may have its own exit and final walk. Preserve that choice in the map, API, frozen predictions and replay. Run `python tools/compare_joint.py` for the published figures. Keep 26 October separate because we inspected those errors while choosing the rule.

| Area | Files | What to check |
| --- | --- | --- |
| Passenger page and map | `web/index.html`, `web/app.js`, `web/style.css` | Two endpoints, an arrival time and the walk, wait and ride breakdown |
| JSON API | `transit/api.py`, `transit/contract.py`, [OpenAPI](docs/openapi.json) | Query with coordinates, a stop name and an unknown stop |
| Service search | `transit/schedule.py`, `transit/router.py` | The service date after midnight, route direction and time available for a change |
| Waiting and recommendations | `transit/boarding_history.py`, `transit/preferences.py` | Run the boarding history and service strategy tests. Check Recommended and Earliest arrival separately. Keep historical estimates distinct from confirmed vehicle positions. |
| Walking and travel times | `transit/walking.py`, `transit/eta.py`, `transit/live.py` | Reached boarding side, GPS quality and time known at departure |
| Test evidence | `transit/field_trials.py`, `tools/`, `tests/` | Keep a later observation separate from an earlier forecast |

## Data needed

The original DTC v32 timetable is 30,058,932 bytes, with SHA-256 `8eb05d9c21e7a6b42d7b49de45cb095b70ddee5b8f7716859330c9784c322f05`. It contains 6,862 stops, 2,574 route records and 80,357 trips. Keep it zipped. A newer official feed may change platform IDs, routes and answers. Set `DELHI_GTFS_ZIP` to use a different local path. The first run writes a SQLite index in `data/`.

The Git repository supplies `data/walk.npz` and the drawing layer, `data/walk-meta.json`, the weekday and weekend aggregate ETA models and their holdout metrics. It also supplies a summary of registered forecast comparisons. Individual GPS packets, full vehicle trajectories and Google Maps screenshots are held outside this public release. The submitted prototype includes extra historical replay and evidence screens.

## Testing and rebuilding

The prepared `data/boarding-history.npz` holds October passage minutes by route and platform. Atlas checks the timetable fingerprint and chooses a historical cutoff using both the request and forecast clocks. The supplied file uses 1–24 October from 25 October, and the full month from 1 November. Earlier requests use other available evidence. The October comparison uses a separate earlier cutoff described in the report. [Builder](tools/fit_boarding_history.py)

Run `python tools/summarize_nearby_replay.py --ledger docs/wait-comparison.csv` to verify the recorded errors. Use `python tools/check_pickup_calibration.py` to compare the earlier forecasts and the experimental pickup adjustment. Preserve earlier ledgers when changing the search or scoring. Evaluate any new weights on separate requests and report missing observations.

For a direct recommendation, check that an alternative exit uses the same boarding platform and adds a usable line. Its latest boarding time must include the new walk and keep the correct date across midnight. The API gives these comparison times separately from predicted departures. Check the directions and return button at phone width.

In the virtual environment from the README, install the build dependencies. These suites run without fetching the Delhi timetable. They check transfers, departures after midnight, buses about to leave and the pedestrian graph.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -p test_router.py -v
python -m unittest discover -s tests -p test_journey_positions.py -v
python -m unittest discover -s tests -p test_boarding_alerts.py -v
python -m unittest discover -s tests -p test_walking.py -v
```

For a city-scale check, supply v32 and run `python run.py --offline`. Open `/api-guide` and run its coordinate query. Each itinerary should satisfy walk + wait + ride = total. The original research suite requires additional raw archives and dated witness captures. Vehicle-identity exclusion IDs for that audit can be supplied locally using `DELHI_AUDIT_EXCLUDED_VEHICLES` as a comma-separated list.

To reproduce the weekday model, use the [organizer’s October GPS archive](https://delhi.transportstack.in/hackathon/) and extract the `bus_movements_YYYY_MM_DD.db` files for 12, 13 and 15 October into a local folder. From the repository root run:

```sh
python tools/train_eta.py --db-dir PATH_TO_DAILY_DATABASES
```

Training uses 12–13 October. The held-out comparison uses 15 October. For the weekend fit, use the same archive, retain 10, 11 and 17 October and run:

```sh
python tools/train_eta.py --db-dir PATH_TO_DAILY_DATABASES --data-dir data/weekend --train 2026-10-10 2026-10-11 --holdout 2026-10-17 --late-evening
```

The [walking build](docs/walking.md) explains foot access, map coverage and its source checksum. Serving requests load the separate `data/walk-crossings.json` layer. The original walking graph remains available for reproducing signed field studies. Verify changes against the [crossing tests](data/crossing-access-check.json) and the [journey comparisons](docs/journey-access-check.md). For live operation, omit `--offline`. The public Reclaim feed can supply updates; the optional official feed needs an authorized key in `DELHI_GTFS_RT_KEY`. Keep keys outside Git.
