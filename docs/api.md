# Using the journey API

Use the [hosted API guide](https://iitboys-delhi-bus-atlas.vercel.app/api-guide) or [run the planner locally](../README.md#run). The competition recording shows an earlier version.

## Choosing how many times to change buses

Set `max_transfers=0` for direct services or choose 1, 2 or 3. The default is 3, so a journey can use up to four buses. Atlas checks each transfer in order. The walk between platforms must be at most 400 m. Even at the same stop, Atlas allows 90 seconds to change. That allowance is already in the wait. `transfer_walk_seconds` is the sum of all transfer walks. Read `legs` for the individual times.

Recommended can put a simpler journey ahead of one with two or three changes when the simpler option involves no more walking and the extra changes save less than 10% of the total time. Earliest arrival keeps the fastest forecast first. The [search description](bus-changes.md) explains what the planner can miss. In `limits`, `max_transfer_candidates` describes the original one-change passes only.

## What happens if the walking map has a gap?

* Atlas first looks for a street route. A walk with `alternate_snap=true` uses a second nearby street. Check the short approach on the ground.
* When the map has a gap, Atlas automatically allows 30% more than the straight-line distance at 4.5 km/h. This works at the start, between buses and at the destination. Set `allow_estimated_walks=false` to require mapped walks.
* Display the warning on every leg with `estimated=true`. Its time is already included. Its geometry is empty. Never draw a line across the gap. With `possible_barrier=true`, a road, fence or other obstacle may make the walk impossible. Even an unflagged estimate needs a local check. Atlas keeps mapped detours and respects the walking limit.
* If a complete journey is unavailable, the API can offer a ride to a nearby exit. When even that fails, `nearby_stop_service` can give a stop-to-stop example. The first search looks within 800 m and assumes you can be at the platform 15 minutes after departure. If that fails, Atlas can look within 1.1 km and allow 20 minutes. A smaller requested limit applies to both searches. The distances at the ends are straight lines. The times are assumptions. Changes still need mapped walks. The example stays outside `journeys` and the full-trip score. In the app, check how to reach the stop, then search from it at your own time.

## When different buses need different exits

Start with the first journey. If it includes `boarding_options`, the passenger can take the first suitable bus across the main directions and those alternatives. For each set of directions, read the **last bus leg**. Its `boarding_routes` lists the lines to use, its `to` gives the stop to get off at and the walk that follows leads to the destination. Show these choices together at that platform. If the journey involves a change, the choice applies after the change.

The main arrival is one representative journey from past days. An alternative shows a representative trip for its exit. Switch the complete directions and map together. Adding the alternative walk to the main ride would give the wrong total. The field can be absent or empty. The separate `other_exits` suggestions below are outside the first forecast.

[Try a search with several exits](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.695213%2C77.214096&to=28.682082%2C77.197945&depart=2026-10-26T08%3A35&preference=balanced&limit=5) · [How the planner compares them](technical-note.md#choosing-a-platform-and-an-exit-together)

## When the next bus looks hard to catch

In Recommended mode (`preference=balanced`), display `selection_note` if present. It explains why the first choice changed. Even when you ask for one journey, Atlas compares up to five. The printed times describe the services in the directions. A comparison using older GPS records can change their order.

### Will I reach the next stop in time?

Read `transfer_risk` on the journey. Each entry describes one change in travel order. For example, if 9 of 16 comparable days gave the traveller enough time to change, `probability` is 0.5625. Display the counts with the estimate. GPS cannot tell whether the passenger boarded or whether the next bus left on time.

| Field | What the passenger should understand |
| --- | --- |
| `stop`, `route`, `departure` | Where to change, which bus to look for and when it is due |
| `on_time_days`, `checked_days`, `eligible_days` | Days with enough time, days we could assess and all comparable days. A missing day stays unknown. |
| `probability` | Fraction ready by the time shown. Null when fewer than four days or fewer than half the eligible days had enough records. |
| `recovery_days`, `recovery_delay_seconds` | On late days with another suitable sighting, how many such days there were and the average delay from the advertised departure to that sighting |
| `late_ready_at` | Optional example for a backup search. Use this dated time, the next bus leg’s starting platform and the original destination. It already includes the transfer walk and boarding allowance. |

A missing `transfer_risk` can mean a direct trip, unavailable history or a journey with dated bus evidence that takes precedence. Treat it as unknown for a change. Never display it as 100%.

When this check changes the first recommendation, `risk_comparison` compares only days with evidence for both options at every boarding stop. It counts days when at least one change would have been too late on each option. This can be a smaller sample than the individual change counts. `median_delay_seconds` describes how much later the recommended journey would typically finish, counting early arrivals as zero delay. It does not move any departure. Earliest arrival shows the same evidence without using it to change the order.

[How we tested the ranking](transfer-risk.md)

Read the main journey as a whole. Never add a delay to the first ride and leave the change untouched. If the usual pickup would miss the next bus, Atlas searches for a later service. It uses the same forecast cutoff, walks between platforms, boarding allowance and service calendar. Read `connection_update.status` when present.

| Status | What to display |
| --- | --- |
| `replanned` | Show the new main journey. Offer `earlier_journey` only if the passenger can board by `board_by`. |
| `backup` | The earlier connection often worked at this exact minute. Show the main journey and offer `backup_journey` if the bus runs late. |
| `no_replacement` | Flag the main arrival as conditional. The search found no complete replacement within its limits. |

Switch all legs, times and map geometry together. The alternative starts at the original departure time. The status describes a forecast. It cannot establish that someone missed the bus. [Method and tests](connection-study.md)

## Other buses from the same stop

Two different times can matter at the first stop. The bus leg’s `departure` is the time used for this itinerary, including any connection. The optional `first_bus_forecast.at` answers a separate question. Around the time you would reach the stop, when did GPS usually see one of the listed lines? It can be earlier or later. Replacing the departure with that time would require planning the connection again.

For a historical estimate, use `first_bus_forecast` when present. Atlas looks up to eight hours ahead on earlier days so it can see morning service after a long overnight gap. It needs sightings on at least three comparable dates. The median wait counts only checks with a sighting. Show low coverage when `sighted_checks` is less than half of `samples`. A protected vehicle update takes precedence. A missing estimate cannot establish a cancellation.

Atlas checks every two minutes from ten minutes before to ten minutes after the end of the walk, within the same calendar day. It uses earlier weekdays for a weekday search and earlier weekends for a weekend search. Only complete historical windows qualify. The separate `pickup_outlook` describes the first three hours and supplies the short-wait comparison used in ranking. The percentages refer to checks. Several checks can come from the same day.

| Field on the first bus leg | What to show |
| --- | --- |
| `pickup_outlook.days`, `samples` | Number of dates and clock times checked in total. The field is absent without enough history or any matching report. |
| `within_30_pct`, `within_hour_pct` inside the outlook | Share of checks with a sighting within 30 or 60 minutes. A missing report counts against coverage. |
| `median_wait_s`, `median_at` | Time by which half the checks found a bus. Both are null if fewer than half found one within three hours. |
| `sighted_days`, `sighted_checks`, `observed_wait_s` | Counts with a matching report. Where the overall median is unknown but at least three dates had a sighting, Atlas also describes the middle wait among checks with a report. Missing buses could make that figure optimistic. It does not set the departure or rank. |
| `first_hour_wait_s` | Average wait with each observation capped at one hour. The balanced search uses this to compare options. |
| `first_bus_forecast.connection_at_risk` | The typical pickup would leave too little time for the next bus with the ride, walk and change allowance shown. |
| `confirm_exit_stop` | Ask whether this particular bus goes as far as the exit shown. |
| `check_destination_routes` | Other lines with at least one suitable run. Check the destination before boarding. The ordinary wait excludes these alternatives. |

At the top level, `other_starting_stops` lists nearby boarding platforms without mapped directions, within the smaller of 800 metres and the selected walking limit. If `ready_at` is present, the search already considered this stop with the estimated `walk_seconds`. A separate search can use the supplied stop and time. With no allowance, `straight_line_m` gives proximity only.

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

If the preferred trip uses historical waits for the first bus and the timetable for the change, Atlas checks for an earlier option with stronger evidence. It must require no extra changes and have usable pickup history for the whole journey on at least four out of five comparable days. Atlas leaves a live vehicle match in place. The response explains this choice with `recommendation_reason=earlier_with_history`. The day count measures available observations. It cannot tell us whether a passenger made the connection.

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

When `recommendation_reason` is `shorter_historical_wait`, Atlas has highlighted a second option alongside the recommendation. Its displayed and cautious first waits add up to less than the original choice’s. An individual wait can still be longer. The alternative must cover at least as many days, require no extra change and add less than 10% to the original duration. The [technical note](technical-note.md#choosing-between-close-arrivals) gives the calculation. The rule only affects Recommended. Earliest arrival sorts by the predicted finish.

When the first pickup relies on the timetable, Atlas also looks for a better supported option. It normally allows a tenth of the trip time for the difference in arrival and extra walking. A frequently observed direct bus can replace a change without the extra walking penalty. At the same platforms, the gap to the next through bus can justify waiting longer. The response marks this initial preference with `better_supported_pickup`.

### Comparing boarding stops

`max_walk_m` applies separately to the first and last walks. The default is 1,600 metres in both modes. Set a smaller distance, including zero, or increase it to 2,500 metres. A connection between buses still has its own limit. Atlas checks the wider area even when it finds a nearby bus immediately.

The map requests `preference=balanced`. Before it cuts the list to the requested size, Atlas compares whole journeys around the requested minute. For each earlier date it tries departures every two minutes from ten minutes earlier to ten minutes later. A date counts once if at least half the trials work. Atlas needs at least three dates and at least half the eligible dates. It compares the median duration across dates and prefers less walking when the fastest saves less than 10%. This can change the first choice. The displayed itinerary still uses the departure you requested.

| Field | Meaning |
| --- | --- |
| `journeys[].platform_comparison` | Number of usable and eligible dates and the typical whole trip in seconds. A single date contributes its median across usable trials. |
| First bus leg’s `pickup_history` | Number of earlier dates with a GPS report for at least one listed line at that platform in the half hour after the expected end of the first walk. A report cannot confirm boarding or the destination served. |
| `historical_journey_comparison` | Atlas changed the recommendation after comparing the complete trips. For an initial choice with insufficient evidence, the comparison allows for missing one bus when another departure of that pattern is known. |
| `more_frequent_sightings` | The first wait had little support. Another option had more regular reports and fit within the time the original trip would take with a half-hour wait. Atlas keeps the original choice when there is room. |

`preference=earliest` uses the displayed arrival estimate and skips both preferences above. In either mode, a possible barrier or a risky change with no replacement can move a journey down the list. Missing GPS alone cannot establish a cancellation.

A separate list, `direct_from_nearby_platforms`, can appear alongside a complete journey. It covers nearby platforms within 800 metres and the selected radius where Atlas cannot verify the first walk within the limit. `departure_at` is when you need to be there. `destination_at` includes the last mapped walk if you catch the bus. The map never draws a shortcut for this missing first walk.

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
