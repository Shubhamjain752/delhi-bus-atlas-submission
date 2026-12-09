# How Delhi Bus Atlas computes a journey

The [latest journey comparison](transfer-risk.md) checks how often a passenger could reach a change in time. The [earlier comparison](connection-study.md) covers walking estimates and replacement buses.

## Why a direct bus can move ahead of a faster connection

Imagine that changing buses saves ten minutes if everything runs on time. Missing the connection costs half an hour. A passenger who misses it half the time loses 15 minutes on average. The direct bus then looks attractive.

Atlas repeats each shortlisted journey on comparable weekdays or weekends, using the historical bus sightings available when the search was made. It follows one date through all the changes. If the first bus arrived late on a particular Monday, Atlas looks for the next usable bus that same Monday. This preserves delays that affect several services together.

```mermaid
flowchart TD
    start["Leave at the requested time and walk to the first stop"] --> seen{"Did GPS see a suitable bus after the walk?"}
    seen -->|No| unknown["Leave the missing part unknown"]
    seen -->|Yes| ride["Add the estimated ride for that line"]
    ride --> change{"Another bus needed?"}
    change -->|No| finish["Add the final walk and compare the arrival with the plan"]
    change -->|Yes| ready["Add the walk between stops and 90 seconds to change"]
    ready --> check["Record whether the passenger was ready by the advertised departure"]
    check --> next{"Did GPS see an eligible onward bus after that time of readiness?"}
    next -->|Yes| ride
    next -->|No| unknown
```

For each change, Atlas divides the days with enough time by the days it could assess. It withholds the percentage when there are fewer than four usable days or less than half the comparable dates. The ride duration and walking pace remain estimates. A late second bus might still be catchable.

Recommended compares options on dates with sightings at every boarding stop for both. It adds the average delay to each planned duration, counting early finishes as zero delay. This accounts for how often a change is too tight and how much time the next available service could cost. It checks all changes together so a single bad day counts once. A direct route still pays for a late first bus.

An alternative must reduce the frequency of late changes. Atlas keeps the original if the alternative costs over 10% more time after allowing for delays. More walking or more changes must save at least 10%. The planner retains its checks for uncertain crossings, missing replacements and recent evidence for a specific bus. These rules select the first recommendation from a limited set. They cannot guarantee the fastest trip in Delhi.

[Ranking code](../transit/transfer_risk.py) · [API fields](api.md#will-i-reach-the-next-stop-in-time)

Atlas compares the whole journey from the first walk to the destination. The timetable tells it which services to consider. The walking map determines which platforms the passenger can reach. Recorded bus movements help estimate the ride between stops. [Illustrated technical note (PDF)](../submission/02-technical-note.pdf)

```mermaid
flowchart TD
    schedule["Delhi timetable · routes, stop order and service dates"] --> planner
    archive["October bus GPS"] --> profiles["Typical stop-to-stop times by direction, time of day and weekday or weekend"]
    archive --> waits["First suitable bus at each platform on comparable days"]
    waits --> planner
    profiles --> planner
    streets["OpenStreetMap streets, crossings and stairs"] --> walks["A* walking search"]
    walks --> planner
    request["Two places and a departure time"] --> planner["Check direct buses and feasible changes"]
    recent["Recent, matching bus reports available at search time"] --> planner
    planner --> exits["At each platform, compare the ride and final walk for each usable line"]
    exits --> rank["Replay the first suitable bus on past days and compare arrival times across platforms"]
    walks --> gap["For a gap, estimate the time and flag the walk"]
    gap --> planner
    rank --> check{"Would a typical pickup miss a change?"}
    check -->|Yes| later["Search later dated buses and recalculate the remaining journey"]
    later --> api["Journey, evidence, warnings and any backup"]
    check -->|No| api
    api --> map["Passenger map"]
    api --> client["Other apps via GET /journeys"]
```

## When the journey needs more than one change

A passenger can now allow up to three changes or restrict the search to simpler journeys. The [search diagram and code guide](bus-changes.md) explain how Atlas extends each journey by one bus, checks the walk between the correct platforms and recalculates whether the next bus is still catchable. The [December test](december-comparison.md) counts complete routes separately from gaps in the map.

If streets fail to connect, Atlas estimates the walk and flags it. It checks the next departure after the walk and a 90-second boarding allowance. A passenger can switch off estimates. [Walking assumptions](walking.md)

Suppose a passenger needs the 8:20 bus. The walk between stops takes three minutes. With the boarding allowance they must get off the first bus by 8:15:30. Atlas subtracts the first ride to find the latest useful pickup. If past buses usually arrived later, it searches again from the later time. It can change the bus, the transfer point and the final stop. It checks subsequent changes in order. An update tied to a specific vehicle takes precedence over history.

The usual wait includes people reaching the stop up to ten minutes earlier or later. A regular bus could work for this passenger even if it usually fails for someone arriving five minutes later. Atlas keeps the earlier journey first when GPS saw a listed line in time at the requested minute on at least three days and at least half the comparable dates. It offers the later journey as a backup. Otherwise the replacement takes the earlier journey’s place for comparison. If it cannot find a replacement, it marks the earlier connection as uncertain.

The search checks a limited number of combinations. It can miss a better change. Replacement times use services for the requested date and the available ride estimates. A scheduled bus can still run late. [Code](../transit/connections.py) · [API fields](api.md#when-the-next-bus-looks-hard-to-catch) · [Comparison](connection-study.md)

## Choosing a platform and an exit together

Suppose two buses leave the same stop. One drops you outside your destination. The other gets you close enough to walk the last five minutes. If the second bus comes ten minutes earlier and both rides take the same time, taking it saves five minutes. A planner that insists on one exit before comparing the buses misses that choice.

Atlas now makes the comparison before it ranks journeys. It keeps the original fixed routes as alternatives.

1. For every reachable platform in the search, find each line’s quickest combination of ride and final walk. A line must lead to an unambiguous exit. For a change, combine choices only when they share the first ride instructions, the transfer platform and the times the passenger can reach it.
2. Start with the line with the shortest remaining journey. Add lines in order of ride plus final walk. For each list, replay comparable days. Take the first listed bus after the passenger reaches the platform and follow that line to its own exit. A slow bus can make a longer list worse.
3. Require at least three usable days and at least half of comparable days. To choose a list, compare middle finishes with missing days placed last. Break ties by coverage and then the slower days. For display and comparison with other platforms, use a complete journey in the middle of the observed finishes. This keeps its walk, wait and ride consistent.
4. Compare those journeys across platforms. Earliest arrival orders by estimated finish. Recommended also weighs walking, transfers and how often we saw a usable bus. If a change relies on a timetable pickup, a direct service seen on at least four in five comparable days can now take priority even with up to five extra minutes on foot, within the existing 10% journey allowance. A matched live pickup keeps its protection.

This search tests progressively longer lists of buses. It can miss a better subset, an unexamined transfer or a street missing from the walking map. It cannot see which bus will come next without a fresh report. [Code](../transit/joint.py) · [Directions returned by the API](api.md) · [Comparison on separate trips](joint-comparison.md)

## Choosing between close arrivals

Suppose bus A takes 20 minutes and bus B takes 26. If A usually comes in two minutes, letting B pass can make sense. If A usually takes half an hour to arrive, B may be the better choice. Atlas now checks the extra riding time against the wait avoided. It looks at which bus appeared first on each earlier day. Two buses that usually arrive together offer little extra benefit.

There is a second problem with changes. If we look only at days when both buses connected, the first wait can look unusually short. Atlas therefore checks the first stop independently, including earlier days when the connection failed. It warns when the typical first pickup would miss the change.

The two calculations below serve different decisions. The first helps choose a journey. The second tells the passenger whether the first pickup looks realistic, especially overnight.

| Decision | Calculation |
| --- | --- |
| Which journey to recommend | The balanced search checks for listed buses on similar days. It caps each wait at one hour, including checks with no report. It adds only the part of that average that exceeds the wait already in the trip. Another option can move up if it has better evidence of a pickup within half an hour and saves at least 10% of the adjusted journey time. |
| When a bus usually appears | For the lines shown, Atlas checks up to eight hours ahead around the end of the walk on earlier comparable dates. It takes the median wait among checks with a report and requires at least three dates with sightings. The app shows how many dates had evidence. If buses often go unrecorded, that median can be misleading. |

The itinerary keeps the departure needed for the displayed connection. A much later historical pickup triggers a warning. Atlas does not automatically move the rest of the trip to a later connection. A fresh report matched to a particular vehicle takes priority.

[First-bus comparison and remaining errors](first-bus-comparison.md) · [How Atlas compares lines](../transit/common_lines.py) · [How it checks each connection](../transit/boarding_history.py)

Two buses may get a passenger to work a minute apart. At one stop, several lines may take the passenger all the way. At the other, missing a single bus can mean a long wait. Atlas checks which lines serve the exact boarding and exit platforms in order. It excludes ambiguous short workings from the group. A passenger can take the first suitable bus on the list.

For each comparable weekday or weekend day, Atlas looks for the first such bus after the estimated walk. For a change it carries the ride, walk and 90-second allowance forward on that same day. It sorts the complete scenarios by finish time and shows the middle one, so the displayed legs fit together. If too few days have both pickups, it can estimate each leg separately or use the timetable. Dated vehicle evidence takes priority.

When complete records cover at least four out of five comparable days, Atlas also calculates the wait and finish time that covered 80% of those days. The two can come from different days. A missing sighting can mean the tracker went quiet. These figures describe the days we could trace.

Two stops can serve the same destination but have very different waits. The passenger map now checks walks of up to 1.6 km at both ends on the first search. The rider can shorten or extend that distance. At a change, the search keeps separate alighting points until it checks the walk between buses. A blocked crossing at one stop need not eliminate the next one.

For the recommendation, Atlas asks how sensitive each journey is to the departure minute. It repeats the trip at two-minute intervals up to ten minutes either side of the requested time, within the same day. Each trial follows the same historical date through all changes. It takes the first eligible line, adds that line’s ride time and carries the passenger forward to the next stop. It includes the last walk for the exit that line serves.

```mermaid
flowchart LR
    A["Reachable stops at both ends"] --> B["Direct buses and up to three changes"]
    B --> C["Check walks, waiting and each onward bus"]
    C --> D["Compare whole trips on earlier dates"]
    D --> E["Check whether GPS supports a short first wait"]
    E --> F["Show three choices and up to two more"]
```

A date contributes one typical duration if at least half the departure times have a complete chain. Atlas compares these daily medians when at least three dates and half the eligible dates qualify. Among options close to the fastest, it favours less walking. A saving of 10% earns priority. The replay changes which journey comes first. Each route card still gives the forecast for the requested minute.

A short scheduled wait can be misleading. If fewer than half the dates show a listed bus in the next half hour, Atlas tests what would happen if the rider waited that full half hour. It can recommend another journey with more regular sightings if both its displayed and typical durations fit that time. Thirty minutes is a comparison window. Missing reports cannot establish a cancellation. A current vehicle match takes precedence. [Decision rules and API fields](api.md#comparing-boarding-stops)

An earlier part of the ranking can also offer a shorter wait as a second choice. It requires at least as many complete dates, no extra change and less than 10% extra journey time. It uses this score in seconds.

```text
score = journey duration + walking time
        + (displayed first wait + slower-day first wait + spread in finish times) / 3
```

The spread is the difference between the middle and the 80th percentile finish. Counting walking again expresses a preference for less walking. The equal weights are a design choice. We tested putting that alternative first. Pickup predictions got worse on average, so the score leaves the first choice in place. Passengers see the original estimated times and can choose Earliest arrival. [Implementation](../transit/boarding_history.py) · [API fields](api.md) · [Comparison and limitations](wait-comparison.md)

Each search can reuse earlier lookups for the same line, platform, passenger readiness times and permitted service windows. This saves repeated work on busy routes. The cache lasts for that search.

### Extra suggestions outside the forecast

When the first journey already includes several exits, the map shows those directions together. Otherwise the following older feature can offer extra choices outside the forecast.

A bus to the next street can be useful even if it misses the recommended exit. For a direct recommendation, Atlas checks other direct journeys from that exact boarding platform. It looks for additional lines with historical boarding evidence and a mapped walk from a different exit. Both the final walk and the combined ride and final walk must be within five extra minutes of the original. Atlas shows up to two exits, favouring the ones that add the most new lines. Opening an exit displays its own map and directions. For each extra line Atlas subtracts that ride and the new walk from the original arrival time. This gives the latest boarding time that would match the original estimate. A passenger can use it if that bus arrives first.

## Service and geometry

Atlas uses the Delhi timetable supplied for the event, DTC v32. It contains 6,862 distinct stop IDs, 2,574 route records and 80,357 trips. The organiser’s data sheet describes 10,559 stops, 2,403 routes and 89,393 trips. The database indexes the records in the supplied ZIP into 3,498 ordered stop-and-timing patterns. Its SHA-256 is `8eb05d9c21e7a6b42d7b49de45cb095b70ddee5b8f7716859330c9784c322f05`. [Data sources](../CREDITS.md)

The service calendar and stop order determine which buses can serve a journey. After midnight, a bus can still belong to the previous service day. The map uses the published road shape when it aligns with the stops. Otherwise the API labels the line `ordered_stops`, a schematic connecting the stops. [Schedule and routing code](../transit/router.py)

## Travel-time estimation

The boarding history and ride history answer different questions. The first estimates when a suitable bus might reach a platform. The second estimates how long a bus takes once the passenger is on board. The repository includes both. The hosted competition demo predates the December boarding changes. [Latest tests and comparison](wait-comparison.md)

We measure how long the same bus takes to reach consecutive stops in the right order. Time at traffic lights and stops stays in the measurement. The historical fit excludes duplicate fixes, reports over 90 seconds old at receipt and broken sequences. It stores the median and sample count by route, ordered stop pair and two-hour period. Weekdays and weekends have separate profiles. A sparse time window borrows from the pair’s other hours and the broader route. The timetable supplies the starting estimate when GPS history is missing. [Estimator](../transit/eta.py)

The public planner reads compressed weekday and weekend files from its deployment on Vercel. For November journeys they contain all 31 days of October history. For an October replay the planner chooses the earlier history available by the forecast date. New weeks enter the model when the files are rebuilt. [Training dates and coverage](october-gps-coverage.md)

Recent reports can change a prediction. For example, if three buses have completed the same stretch in the past half-hour and the live feed is fresh, the recent median and the existing estimate receive equal weight. For a particular bus, an upstream sighting or an operator stop prediction must agree with the dated trip and direction. Atlas checks when the report was received and whether vehicle identities conflict. A feed status alone says little about the evidence for an individual ride. [Live adapter](../transit/live.py)

## Passenger routing

1. **Walk to a platform.** Atlas finds a path on OpenStreetMap streets, crossings and stairs. A* uses the straight-line distance remaining to guide the shortest-time search. A divided road may require walking to a crossing. For the same Shivaji Stadium stop, Atlas estimates five minutes to Rajiv Chowk Gate 7 and nine minutes to the pin inside Central Park. The gate walk includes an estimated 26 m between the kerb and the entrance. An offline audit flags similar gaps for review. [Walking assumptions](walking.md) · [Gate audit](gate-audit/README.md)
2. **Check what can be boarded.** The bus must serve the boarding and exit platforms in the right order. At each change, add the preceding ride’s arrival time, a mapped walk of up to 400 m and 90 seconds to board. The original search checks direct services and up to 180 connections per one-change pass. The new search scans routes in rounds, one per additional bus. It rechecks promising sequences with the normal timing model. The shortlist and four-hour limit can miss a connection. [Search limits and optional estimates](api.md)
3. **Compare the whole trip.** For similar walks, a minute saved on foot can outweigh a smaller gain in arrival time. A substantially longer walk can rank first when it cuts the journey by at least 10%. The map shows three choices when available, with up to two more under *More options*. A passenger can switch to *Earliest arrival*. The API defaults to arrival order. [Ranking rules and Delhi examples](vivek-vihar-route-check.md)

When the map cannot establish a walk, Atlas can list departures from up to two nearby platforms separately. Their clock starts at the platform. Opening a direct bus leg also shows other lines serving the same pair of platforms within the applicable window. [Platform access checks](journey-access-check.md)

## Try the December planner

Run the repository version and use Recommended. Enter `28.533939,77.230846` and `28.566949,77.225115`, leaving at 6:44 a.m. on 3 December 2026. The first journey boards at Shaheed Bhagat Singh College and changes at Central School. Compare it with Sheikh Sarai More. The map also offers a direct bus separately because Atlas cannot verify the final walk. [What GPS showed](nearby-stop-replay.md)

For a direct example, enter `28.633064,77.215455` and `28.643911,77.188747` at 6 a.m. on the same date. Open the other buses from Shaheed Bhagat Singh Marg. The 943UP can take you to Karol Bagh Metro Station. Boarding by about 6:21 would match the recommended arrival around 6:31. That comparison assumes the estimated riding time.

## The November competition demo

Open the evening Rohini trip at 5:30 p.m. on 24 November. *Recommended* gives the direct 102ADOWN. Under *Earliest arrival*, the 808STDOWN connection saves 49 seconds and adds about 15 minutes on foot. Open its bus leg to compare the scheduled pickup with the evidence that the run started. Atlas confirms a start only after it has received GPS reports placing the bus at the first passenger stop and then the second. A missing sighting leaves the scheduled option available. The actual time the bus left the depot yard is unknown. [Try the trip](https://iitboys-delhi-bus-atlas.vercel.app/?example=rohini-evening) · [Departure study](november-departure-audit.md)

The map uses the same `GET /journeys` endpoint as any other client. Supply `from`, `to` and `depart` as Delhi local time or with a time-zone offset. A place can be a stop name, stop ID or pair of coordinates. The JSON reply gives the boarding and exit stops, routes, any change, the walk, wait and ride times, and the evidence behind each estimate. Use `compare_hour` to try a second departure hour. [Interactive API guide](https://iitboys-delhi-bus-atlas.vercel.app/api-guide) · [API reference](api.md)

## Interpretation

On 5,941,620 observed rides between consecutive stops, the timetable missed by 55 seconds on average. Atlas trained on four days of GPS missed by 51 seconds and Atlas trained on 1–24 October missed by 34 seconds. Both models predicted the same seven unseen dates without recent updates. These results measure time spent on a moving service, including stops along the way. A rider’s wait, ability to board and final arrival need observations of the passenger. [October comparison](october-eta-candidate.md) · [November forecasts and observations](../submission/05-validation.pdf)

The design draws on Tokyo’s use of recent running times, New York’s matching of vehicles to routes and London’s stop-level arrival estimates. These are design references. The measured results above come from Delhi. [Tokyo Toei](https://tobus.jp/sp/blsys/disclaimer?ln=ja) · [New York MTA Bus Time](https://bustime-classic.mta.info/wiki/Technology) · [London Countdown](https://content.tfl.gov.uk/live-bus-arrivals-api.pdf) · [Round-based transit routing research](https://www.microsoft.com/en-us/research/publication/round-based-public-transit-routing/) · [Delhi ETA research](https://arxiv.org/abs/1906.09925)

## Accuracy work in order of rider impact

The next field test is to record when passengers reach the platform, board, change buses and reach their destinations. Save both planners’ forecasts before departure and include missed buses and failed searches. Better coverage of first-stop departures, gaps between buses and vehicles sharing an identifier would help test waiting times. Door events or more frequent GPS fixes could also separate time spent boarding from other road delays. [First-bus evaluation](first-direct-bus.md) · [Validation report](../submission/05-validation.pdf)
