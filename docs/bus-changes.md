# How Atlas finds a journey with several changes

Atlas also checks how often there was enough time to change buses on comparable days. [See the four journeys that led to this change and the test on 168 more trips](transfer-risk.md).

Suppose your first bus reaches a junction at 9:10. The next bus leaves at 9:13 from a stop across the junction. If the mapped walk takes two minutes, Atlas allows another 90 seconds to board. You would be ready at 9:13:30. The planner must try a later bus or a different connection. It repeats that calculation at every change, then adds the walk from the last stop to your destination.

The November version stopped after one change. That was an implementation choice in the [original router](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/blob/c001df8/transit/router.py). There was no passenger or competition requirement for that limit. The map now offers direct buses or up to one, two or three changes. The default allows four buses. Reducing this limit is useful if you have luggage, are travelling with children or want fewer opportunities to miss a connection.

## What the search compares

```mermaid
flowchart TD
    A["Start, destination and departure time"] --> B["Find walks to boarding stops and from possible exits"]
    B --> C["Check direct buses and nearby one-change options"]
    C --> D["Extend the search one bus at a time"]
    D --> E["For each possible change, add the platform walk and 90 seconds"]
    E --> F{"Another round allowed?"}
    F -->|Yes| D
    F -->|No| G["Check the shortlisted journeys against dated services and available forecasts"]
    G --> H["Estimate waits from comparable days where possible"]
    H --> I["Compare arrival at the destination, walking and number of changes"]
```

* **Start and finish.** Atlas checks both ends within a 1.6 km walking limit even when it has already found a nearer bus. The passenger can change this distance. A stop name can refer to platforms on opposite sides of a road.
* **Between buses.** Each connection can use the same platform or a directed walk of up to 400 m. Two different platforms at identical coordinates do not establish a crossing. The walking estimate includes time for mapped stairs and signalised crossings. A 90-second allowance is part of the wait at each change. The screen counts it once.
* **Which bus to board.** The timetable narrows down possible journeys. Atlas checks shortlisted connections again with the predicted arrival of the preceding bus. A later arrival can make a different bus the first one you can catch. The service calendar, after-midnight runs, skipped stops and available vehicle updates matter here. Where historical evidence is sufficient, Atlas also follows the sequence of eligible pickups on comparable past days. It keeps a separate walk and readiness time for every change.
* **Which journey to show.** Earliest arrival sorts by the predicted time at the destination. Recommended weighs time and walking. If its leading choice has two or three changes, a simpler option with no extra walking can take priority when the extra changes save less than 10% of the total time. The planner can also favour better-supported pickups. See the [ranking rules](technical-note.md).

## Why the second option can be simpler

On the [trip near Akshardham](https://iitboys-delhi-bus-atlas.vercel.app/?example=akshardham), the first choice involves two changes. The next choice has one change and takes about a minute longer. We moved this simpler option ahead of two similar four-bus trips after inspecting the map. The first recommendation, which we score in the comparison, stayed the same. [How the other cards are ordered](api.md)

For a [three-change example](https://iitboys-delhi-bus-atlas.vercel.app/?example=ghitorni), start near Vigyan Bhawan at 9:22 a.m. on 25 October. Follow the proposed changes at Krishi Bhawan, Kidwai Nagar and Sultan Pur Estate. Atlas predicts arrival near Ghitorni around 11:10 a.m. The recordings could not establish the first pickup. These links supply only the places and departure time. The planner computes both itineraries when you open them.

## When the walking map has a gap

A short distance on the map can hide a railway, a wall or a divided road. Atlas looks for a mapped route first. Its routes can use ordinary streets open to pedestrians as well as dedicated footpaths.

If the closest street does not connect, Atlas can check another nearby attachment. It checks direction and mapped obstructions. The small link from a pin to a street is still an assumption. The map cannot guarantee access on the day.

When the map has a gap, Atlas now estimates the walk automatically. Like Raftaar, it allows 1.3 times the straight-line distance. Atlas assumes a walking speed of 4.5 km/h. The app shows the time and a warning. It leaves the missing stretch blank on the map. Turn off **Estimate walking time when the map has a gap** to require mapped links.

If the usual pickup would leave too little time to change, Atlas also looks for a replacement journey. [How it checks a change and what improved](connection-study.md)

If the missing walk rules out every complete trip, the map can still suggest a bus to a nearby stop. Sometimes it can only show the section between two stops. It shows the time you would need to reach the first stop and leaves out the unknown arrival at your destination. You can check the missing walk in [Google Maps](https://developers.google.com/maps/documentation/urls/get-started#directions-action). Choosing that button sends the two points to Google. Use the suggested stops to search again at the time you expect to be there.

We went back to [15 requests Raftaar could answer](known-walks.md). We also checked whether [walking alongside divided roads](walking-surface-audit.md) would close the gaps. Road access and crossing locations both matter.

## How far the search goes

The [additional search](../transit/changes.py) borrows the idea of one round per boarding from [RAPTOR, tested on London transport data](https://www.microsoft.com/en-us/research/publication/round-based-public-transit-routing/). Atlas uses a bounded search. It retains the earliest arrival at each platform in a round, breaking ties on walking time. It scans active stopping patterns in order and skips repeated lines in the additional search. Per round, it rechecks up to 48 early finishes plus up to 16 that score well on time and walking. The existing direct and one-change search runs alongside it.

This can miss a useful later arrival at an intermediate stop, a line that runs well ahead of its timetable or a connection outside the shortlist. The four-hour limit and the cap on changes also exclude some trips. A missing result means Atlas found no eligible journey under these conditions.

For a quick start, the repository includes a [table of platform walking times](../data/platform-walk-times.json.gz). The planner checks that its street data, platform coordinates and walking code match. It rebuilds the directions for each shortlisted walk. If the table is missing or stale, it computes the times during the search. After changing the map, run `python tools/build_transfer_index.py` to refresh the table.

## Design references

[London](https://tfl.gov.uk/plan-a-journey/) lets passengers trade off speed, walking and changes. [Tokyo Metro](https://www.tokyometro.jp/lang_en/station/tokyo/index.html) shows exits separately, including access restrictions. [New York’s MTA](https://bustime-classic.mta.info/wiki/Help/MobileSearching) groups arrivals by stop and line. These are useful passenger decisions in Delhi too. Atlas exposes a change limit, distinguishes mapped entrances where available and lists usable lines at a platform. Delhi’s own timetable, street map and bus observations supply the estimates.

[API parameters](api.md) · [Routing tests](../tests/test_multi_change.py) · [Browser checks](../tools/check_changes_browser.py) · [How we compared GPS evidence](promon-verification-audit.md)
