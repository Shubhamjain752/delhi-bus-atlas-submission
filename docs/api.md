# Using the journey API

Use the [hosted API guide](https://iitboys-delhi-bus-atlas.vercel.app/api-guide) or [run the planner locally](../README.md#run). The competition recording shows an earlier version.

## Choosing how many times to change buses

Set `max_transfers=0` for direct services or choose 1, 2 or 3. The default is 3, so a journey can use up to four buses. Atlas checks each transfer in order. The walk between platforms must be at most 400 m. Even at the same stop, Atlas allows 90 seconds to change. That allowance is already in the wait. `transfer_walk_seconds` is the sum of all transfer walks. Read `legs` for the individual times.

Recommended can put a simpler journey ahead of one with two or three changes when the simpler option involves no more walking and the extra changes save less than 10% of the total time. Earliest arrival keeps the fastest forecast first. The [search description](bus-changes.md) explains what the planner can miss. In `limits`, `max_transfer_candidates` describes the original one-change passes only.

## What happens if the walking map has a gap?

* By default, every walk in a complete journey needs a mapped connection. A walk with `alternate_snap=true` uses another nearby street because the closest one did not connect. Check the short approach on the ground.
* With `allow_estimated_walks=true`, some journeys may include a distance estimate where the map is incomplete. These legs carry `estimated=true`, a warning and empty geometry. Do not draw directions for them. The time assumes 1.3 times the straight-line distance at 4.5 km/h. Known barriers, existing detours and one-way restrictions can rule out this estimate.
* If a complete journey is unavailable, the API can offer a ride to a nearby exit. When even that fails, `nearby_stop_service` can give a stop-to-stop example. The first search looks within 800 m and assumes you can be at the platform 15 minutes after departure. If that fails, Atlas can look within 1.1 km and allow 20 minutes. A smaller requested limit applies to both searches. The distances at the ends are straight lines. The times are assumptions. Changes still need mapped walks. The example stays outside `journeys` and the full-trip score. In the app, check how to reach the stop, then search from it at your own time.

## When different buses need different exits

Start with the first journey. If it includes `boarding_options`, the passenger can take the first suitable bus across the main directions and those alternatives. For each set of directions, read the **last bus leg**. Its `boarding_routes` lists the lines to use, its `to` gives the stop to get off at and the walk that follows leads to the destination. Show these choices together at that platform. If the journey involves a change, the choice applies after the change.

The main arrival is one representative journey from past days. An alternative shows a representative trip for its exit. Switch the complete directions and map together. Adding the alternative walk to the main ride would give the wrong total. The field can be absent or empty. The separate `other_exits` suggestions below are outside the first forecast.

[Try a search with several exits](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.695213%2C77.214096&to=28.682082%2C77.197945&depart=2026-10-26T08%3A35&preference=balanced&limit=5) · [How the planner compares them](technical-note.md#choosing-a-platform-and-an-exit-together)

## Other buses from the same stop

For a direct first choice in Recommended, `other_exits` can contain up to two more places to get off. Each entry gives a complete `journey` with the walk from that exit. Match its `additional_route_ids` to the bus leg’s `boarding_routes` to see the extra lines. The boarding platform must match exactly. The map lets passengers open those directions and return to the recommended journey.

Each extra line adds at most five minutes to the estimated ride plus final walk if boarded at the same time. The final walk itself can also grow by at most five minutes. The times shown when you open the other journey refer to its full group of suitable buses. A specific line can take longer. The first recommendation and its predicted time are scored separately.

For each extra route, `board_by_to_match_arrival` subtracts that line’s estimated ride and the new final walk from the recommended arrival time. For example, to arrive by 9:00 with a 20-minute ride and a five-minute walk, board by 8:35. The time carries the Delhi date and offset. It gives no assurance that a bus will appear by then.

## Finding the right platform

A typed stop name can refer to several nearby platforms. If the first match returns no bus, Atlas checks up to two more platforms at each end with the same official name within 250 metres of that match. The response gives the selected platform IDs and flags an ambiguous name. Passing a stop ID or coordinates fixes that endpoint. The other-hour comparison uses the same resolved endpoints. In the stop picker, `via_stop` names a common next stop on services boarding there when one is available.

If Atlas cannot map the last walk, `nearby_alighting_option` can show a bus that ends near the destination. Its arrival time is at the bus stop. The remaining distance is measured in a straight line. When complete journeys are also available, Atlas can show a direct bus alongside them. In that case `final_walk_budget_seconds` tells you how quickly you would have to walk from the stop to beat the earliest displayed arrival. A passenger who knows the area can judge whether that is realistic. If only a partial journey is available, `estimated_walk` can supply an independently mapped street route and crossing warning.

Start the planner and open the [runnable guide](http://127.0.0.1:8765/api-guide). The first example accepts two places, a departure time, and returns routes, stops and a breakdown of walking, waiting and riding.

| Request | Result |
| --- | --- |
| `GET /stops?q=AIIMS` | Matching boarding platforms and their coordinates |
| `GET /stops?q=Rajiv%20Chowk&include_entrances=true` | Includes the mapped street entrance at Metro Gate 7. The passenger can select it as a destination. |
| `GET /journeys?from=2839&to=2363&depart=2026-11-22T15:00` | Earliest estimated destination arrivals between these platforms |
| `GET /journeys?from=2433&to=9561&depart=2026-11-24T10:57&preference=balanced&limit=5` | Journeys from Vivek Vihar to the GTFS platform named Rajiv Chowk Metro Station |
| `GET /journeys?from=2433&to=Rajiv%20Chowk%20Metro%20Gate%207&depart=2026-11-24T10:57&preference=balanced&limit=5` | Journeys ending at the street entrance in A Block. A coordinate destination stays at the specified pin. |
| `GET /arrivals?stop=2839&route=1882` | A platform estimate for this route at the current time |

The API normally lists the earliest estimated arrival first. The passenger map requests `preference=balanced`. Each journey includes every walk, wait and ride. When pickup history is available, Atlas estimates waits for different boarding and exit pairs before comparing journeys on the same line. For a shortlisted interchange it checks which onward bus is reachable and compares the final walks from its possible exits.

Atlas looks at journeys arriving within 15 minutes of the earliest one. It groups together walks that take less than five minutes longer than the shortest walk in that window. Within this group, a minute less walking can justify arriving up to a minute later. A tie goes to the earlier arrival. If the quickest option in this group saves at least 10% of the whole journey over that choice, Atlas puts the quicker one first. The separate rule for stronger pickup evidence can still change the recommendation.

Atlas can offer up to two routes that ask for a longer walk. Each must save at least two minutes or 10% of the full trip compared with the earliest shorter-walk choice. Only a saving of at least 10% can put a longer walk first. A second longer-walk option must reduce walking by at least five minutes or require fewer changes than the first. These comparisons use seconds before rounding. The separate `compare_hour` result gives the fastest journey at that hour.

If the preferred trip uses historical waits for the first bus and the timetable for the change, Atlas checks for an earlier option with stronger evidence. It must add less than five minutes of walking, require no extra changes and have usable pickup history for the whole journey on at least four out of five comparable days. Atlas leaves a live vehicle match in place. The response explains this choice with `recommendation_reason=earlier_with_history`. The day count measures available observations. It cannot tell us whether a passenger made the connection.

If the first 15-minute window yields fewer than three shorter walks, Atlas looks for later services with similar or less walking. It allows up to half the fastest journey’s duration in extra travel time, with a minimum allowance of 30 minutes and a maximum of 45. To fill a remaining place among the first three, it can include a different service with at most 15 minutes of total walking inside that time allowance. Its card shows the later arrival and total walking time.

The map displays the first three choices together and up to two under **More options**. `limit` can request fewer results. `balanced_choices.primary_count` gives the number to show immediately. When supplied, `faster_index` and `less_walking_index` identify the options used to explain a trade-off. `time_saved_seconds` and `extra_walk_seconds` give the size of that difference. Departures a passenger might miss appear in the separate boarding advice.

When a recommended list includes a trip with two or more changes, Atlas keeps the first choice and checks whether the next two cards offer useful alternatives. A hidden option can move up if its total time is within 10% of the first choice or quicker. A trip loses priority if another is at least as good on time, walking, changes and mapped access, and better on at least one of them. Different bus sequences break ties. The map asks for five results so it can compare all five. This display rule leaves the first choice and the Earliest arrival list unchanged.

For each bus leg, `calls[0]` gives the predicted boarding time and its source. The `same_platform_services` list shows other direct lines serving both of the selected stops. An estimate labelled `upstream_gps` in a journey uses a recent reading from this particular bus. Its `boarding_position` supplies the observed upstream stop, when the vehicle reported it, and when Atlas received the reading. Matched provider stop predictions are labelled `live`.

### When the passenger can take whichever bus comes first

Several bus lines may leave from the same platform and reach the passenger’s exit by different streets. Atlas can offer the first suitable bus when earlier GPS sightings give enough evidence. Each member of `boarding_routes` gives its route, stop IDs and estimated riding time. Atlas checks the service day, direction and stopping patterns. It excludes a line when a short-running version could turn back before the exit. The map shows the line taken in the historical scenario used for the displayed estimate.

When `boarding_estimate.source` is `gps_passage_history`, the boarding time is an estimate from comparable days. At a change, Atlas carries forward the first ride, the connecting walk and the time allowed to change before looking for the next bus on that historical day. The journey's `reliability.witnessed_days` counts days with a suitable sighting for every boarding. `eligible_days` includes comparable days with gaps in GPS. Neither measures the probability that a bus ran.

With `mixed_boarding_evidence`, Atlas could estimate at least one boarding separately. Read each bus leg's `boarding_estimate.sample_days` and the source on its first call. Atlas recalculates an onward service after the estimated first ride, transfer walk and time allowed to change.

A leg can also list other usable lines alongside a forecast for one bus. When `boarding_routes` is populated and `boarding_estimate` is absent, the displayed time and any vehicle update refer to the named bus in `route_id`. A listed alternative can be taken if it comes first. On a transfer, `board_by_for_connection` gives the latest estimated boarding time for that line to make the displayed change. Vehicle updates belong to the individual run that supplied them.

`typical_arrival` is the middle simulated arrival on the days with enough evidence. If at least four in five comparable days have evidence, `cautious_arrival` gives the 80th percentile of the simulated arrivals on those traced days. Walking times and ride durations remain estimates. When there is too little history, the timetable can still supply a choice. A recent update for a particular bus takes priority over this historical boarding model.

With that same coverage, the `reliability` object also reports three values in seconds.

| Field | Meaning |
| --- | --- |
| `typical_wait_seconds` | Middle wait at the first stop across complete days. The itinerary follows the day with the middle **finish**, so its displayed wait can differ. |
| `cautious_wait_seconds` | On at least four out of five complete days, a suitable first bus appeared within this time of reaching the stop. |
| `arrival_spread_seconds` | Difference between the cautious and typical finish times. |

When `recommendation_reason` is `shorter_historical_wait`, Atlas has highlighted a second option alongside the recommendation. Its displayed and cautious first waits add up to less than the original choice’s. An individual wait can still be longer. The alternative must cover at least as many days, add at most two minutes on foot, require no extra change and add less than 10% to the original duration. The [technical note](technical-note.md#choosing-between-close-arrivals) gives the calculation. The rule only affects Recommended. Earliest arrival sorts by the predicted finish.

With `preference=balanced`, the planner can recommend a better-supported first pickup when the journey takes at most 10% longer, adds at most two minutes on foot and requires no extra change. For two choices with identical walks and platforms, it also considers half the gap to the next suitable scheduled run, capped at 15 minutes. If the first route number also serves short trips and a different group was witnessed on at least four of five comparable days, the planner allows up to 15 minutes for that group. The response can explain this preference through `recommendation_reason=better_supported_pickup`.

If a balanced search finds no journey within the usual 1.1 km walking distance at either end, it can try up to 1.6 km at each end. The route card shows the longer walk. A search with an explicit walking ceiling keeps that ceiling.

### GPS evidence for an individual departure

For a specific scheduled run, `origin_departure` describes the first public stop. `scheduled_at` is the scheduled departure there. The leg’s `departure` is the estimated pickup at the passenger’s platform. `as_of` records the latest time at which the planner could have received evidence. The status applies to that run alone.

| Status | What the GPS evidence supports |
| --- | --- |
| `unconfirmed` | There is no qualifying observation for that departure. The bus remains eligible. |
| `at_origin` | A matched vehicle was seen at the first public stop. Whether it has left is unknown. |
| `seen_in_service` | GPS placed a matched vehicle farther along the route. The time it left its first stop is unknown. |
| `confirmed_departure` | GPS followed the same scheduled run from its first public stop to the next. The response gives the observation and receipt times for both stops. |

A confirmed start records a past event. It remains available for that run if its GPS signal fades. The hosted planner holds observations on each active server instance. After a restart, or for a past date without a loaded recording, a bus may show as unconfirmed. An estimate based on past journeys can accompany any status. The map’s **Recommended** and **Earliest arrival** settings request `preference=balanced` and `preference=earliest` respectively. [See the 808STDOWN example](november-departure-audit.md) · [Saved OpenAPI schema](openapi.json)

When `GET /arrivals` has two qualifying observations from the previous 30 minutes, `observed_service_gap` describes the last two distinct buses tracked through the same approach to this route's boarding platform. `gap_seconds` is the time between their observed stop passages. The response includes observation and receipt times for both buses. Some buses can be missing from the feed. Use `arrival` and `wait_seconds` for the next-bus forecast. At Shakarpur School Block on 22 November, GPS showed 37 seconds between tracked buses. Atlas estimated another 238 seconds until the next bus. [Delhi replay results](../data/observed-service-gaps.json)

### If the passenger can reach the stop sooner

`earlier_boarding_options` lists direct departures due after the requested start time but before the estimated walk to the boarding platform finishes. Each option names the boarding and exit platforms. It gives the bus’s predicted time at each, the passenger’s estimated arrival on foot (`walk_ready_at`), and the gap in seconds (`seconds_before_walk_ready`). The passenger can compare the two clocks and decide whether their own way to the stop works. The planner makes no assumption about a bike or cab. The regular journey list still uses the mapped walk.
