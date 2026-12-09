# Would I reach the next bus in time?

A short ride to a busy junction can look quicker than walking straight to the second bus. But if the first bus runs late, the passenger may end up waiting through another departure. Atlas now checks how often a change would have worked on similar days and what another wait could cost.

[Open the planner](https://iitboys-delhi-bus-atlas.vercel.app/) · [How the calculation works](technical-note.md) · [API fields](api.md#will-i-reach-the-next-stop-in-time) · [Ranking code](../transit/transfer_risk.py)

**The result is mixed.** In 168 new searches, Atlas changed its first choice 14 times. On the same 27 journeys where we could check a change before and after, the number with too little time fell from 13 to 11. In both improved cases the passenger would still have waited longer for the next bus we could trace. Reaching the stop earlier does not guarantee an earlier arrival.

## We went back to four journeys where the first bus ran late

In the [previous test](connection-study.md), 77 first choices involved a change. GPS gave us enough information to put the passenger at the next stop in time on 22 journeys and too late on four. We could not tell on the other 51. Here we replay those four difficult cases. We knew about them when we designed the change, so we tested the result separately on 168 new journeys.

The counts below describe the original connection. We used earlier weekdays for a weekday trip and earlier weekends for a weekend trip. We then looked separately at GPS from the day of travel to see how the advice held up.

| Original search, Delhi time | Earlier days with time to change | What Atlas now suggests | What the replay tells us |
| --- | ---: | --- | --- |
| Pitam Pura, 28 October at 9:02 p.m. | 9 of 16 | Walk about ten minutes to Vaishali Enclave and take the 761UP directly. The old plan took the 971DOWN first. | This removes the change at Kohat Enclave. We could not reliably identify the first suitable direct bus. |
| RK Puram, 30 October at 5:03 p.m. | 11 of 17 | Walk another 41 seconds in total and take the 610DOWN directly. The old plan started on the D-030UP. | The change disappears, but the first direct bus we could trace came around 5:42 p.m., nearly 32 minutes after the prediction. |
| Baprola towards Munirka, 25 October at 9:02 p.m. | 6 of 7 | Keep the 978UP and change to the 764UP at Najafgarh. | The passenger would have been ready around 10:04 p.m., about 20 minutes after the planned change. All four alternatives started with a bus we first saw roughly two hours later than predicted. |
| Ashok Vihar towards Balak Ram Hospital, 28 October at 10:39 a.m. | 11 of 17 | Keep the 964DOWN and change to the 971ADOWN at Vishwa Vidyalaya. | The passenger would have been ready around 11:13 a.m., about five minutes late. The other connections were also tight enough to miss. The first direct bus we could trace was about an hour later than predicted. |

Two recommendations now avoid the change. The other two still miss the planned time in the replay. GPS could not establish the finish for any of the four revised journeys. A late onward bus could still be caught, and gaps in GPS can hide an earlier service.

[Four reruns, including both other planners](transfer-rechecks.csv) · [Every original option in these searches](transfer-original-options.csv) · [Saved predictions](transfer-rechecks.jsonl.gz)

## What passengers see

Open a journey with a change. Atlas shows how often you would have had time to reach the next stop. Where it can, it also shows how long the next bus took to appear on the difficult days. You can try a later search from that stop without entering your destination again.

Recommended can move a safer option to the top. It compares up to five choices on dates when it could follow the pickups for both plans. It keeps the displayed bus times and factors likely delays into the order. Earliest arrival keeps the original time order. A long wait can still affect a direct bus.

A figure such as 9 out of 16 means the estimated walk and ride would have put you at the stop by the departure shown on nine comparable days. It cannot tell you whether the driver waited or whether you boarded. Missing records stay unknown. Atlas withholds a percentage if it has fewer than four usable days or less than half of the available dates.

## What happened on 168 new journeys

Both versions found a bus journey for 164 searches. The new ranking recommended a direct route instead on eight searches and changed the proposed connection on six more. The table counts only the first change in each recommended journey.

| Result of the replay | Previous Atlas | Revised Atlas |
| --- | ---: | ---: |
| Direct journey | 47 | 55 |
| Enough time to reach the change | 17 | 16 |
| Too late for the time shown | 14 | 11 |
| Change we could not check | 86 | 82 |
| No journey found | 4 | 4 |

Of the 14 previously late changes, two became reachable, one became impossible to check and 11 stayed late. None of the 14 became direct. The eight new direct trips replaced three changes that looked reachable and five we could not check. Counting every direct replacement as a saved connection would overstate the improvement.

### Where the remaining 11 went wrong

We replaced just the first pickup time with the GPS interval and kept the planned ride, transfer walk and 90 seconds to change. This tells us whether the first wait alone used up the time available.

* **Eight were already too late at pickup.** At Dharamshila Hospital, the plan allowed about seven minutes to spare. The first suitable bus we could trace came about 68 minutes later than predicted (`risk-031`).
* **Three needed a longer ride to explain the miss.** At Jhilmil Crossing, the first pickup was close to the prediction. The ride to the change took about 25 minutes longer than the itinerary allowed (`risk-115`).

This comparison holds the printed ride time fixed even if a different eligible line came first. A gap in GPS could hide an earlier bus. The clearest priority is to improve the first wait and carry its uncertainty into the arrival estimate.

### Why a passenger can make the change and still lose time

On 24 November at 5:20 p.m., the earlier planner suggested the 968 and 836 from Nirmal Vihar. The passenger would have reached the change after the time shown, yet GPS placed a suitable bus there roughly a minute and a half after they would have been ready. The new plan, on the 539 and 942, left plenty of time to change. The next suitable bus we could trace took about 25 minutes to appear. The simulated finish was nearly seven minutes later. See `risk-137` in the [trip results](transfer-results.csv).

At Karala, moving the change to Karala Village also put the passenger there in time. The wait rose from about one minute to three. We could not trace the new journey to the end (`risk-120`).

Only three of the 14 changed recommendations had enough evidence to compare both finishes. The direct bus from Punjabi Bagh saved about 15 minutes in the simulation. The direct bus from Shalimar Bagh saved about three. Nirmal Vihar lost about seven. In all three cases the new predicted arrival was further from the simulated finish.

### How much confidence to put in the percentages

Atlas had enough history to give a figure for 92 of the 109 first changes. We could check 27 of those against later GPS. The average estimate was 76%. The replay put the passenger there in time on 16 of 27, or 59%. Even among the 12 estimates of at least 80%, three were late.

The figures are too optimistic in this sample. The calculation varies when buses appear at each stop but keeps each line’s estimated ride time and the walk fixed. A slow first ride can use up the time allowed for the change. The next improvement to test is to vary the ride time as well and predict when the onward bus will pass the stop, even if it is itself late.

## How Atlas compared with Raftaar and Promon

We gave every planner the same start, destination and time. The first three columns count how often we found a journey or could check it. The last two compare the same searches across all four versions. They show the average size of the timing error in minutes. Smaller is better.

| Planner | Journeys found out of 168 | Pickups checked | Finishes traced | Pickup error on 63 shared searches | Arrival error on 10 shared searches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Previous Atlas | 164 | 103 | 19 | 9.98 | 14.45 |
| Revised Atlas | 164 | 100 | 18 | 10.95 | 15.19 |
| Raftaar | 162 | 113 | 24 | 27.26 | 11.99 |
| Promon reconstruction | 167 | 110 | 26 | 20.98 | 12.60 |

One overnight prediction accounts for almost all the average pickup gap between Atlas and Raftaar. Raftaar put pickup about 17 hours later than the first matching bus we could trace (`risk-039`). We kept that search in the table. Without it, the other 62 average 11.08 minutes for revised Atlas, 11.26 for Raftaar and 21.28 for reconstructed Promon. The median pickup errors on the full 63 were 4.99, 5.28 and 9.44 minutes respectively.

* Across the 99 pickups we could compare between the two Atlas versions, average error rose from 16.18 to 16.76 minutes. Across 18 shared finishes it rose from 13.29 to 14.40. The new ranking changes the choice and leaves the individual bus predictions in place.
* Against Raftaar alone, revised Atlas was closer on 38 pickups, further away on 41 and tied on one. For the 15 shared finishes, Atlas was closer on three. Against reconstructed Promon, Atlas was closer on 43 of 76 pickups and five of 11 finishes.
* Among the 42 November and December searches, all three planners had usable pickup evidence on 20. Raftaar averaged 9.46 minutes of error, revised Atlas 10.22 and reconstructed Promon 19.97. Only one finish was comparable.
* Of 21 searches before 4 a.m., the ranking changed none. Revised Atlas offered three direct journeys and 14 with a change. Four had no route. Of the 14 changes, one looked reachable, three looked late and ten were unclear. Only one pickup and no finish could be compared across all three planners.

### How long did the next bus take to appear?

The saved Raftaar and Promon results have no exact onward departure times to score against. As a separate check, we measured the time from being ready at the first change until the first eligible bus we could trace there. We used the same walk and 90-second allowance as the main replay. This extra analysis uses the original saved choices.

| Planner | Journeys with a change | Waits we could check | Median wait on those journeys |
| --- | ---: | ---: | ---: |
| Previous Atlas | 117 | 19 | 14.7 min |
| Revised Atlas | 109 | 15 | 25.3 min |
| Raftaar | 105 | 27 | 11.2 min |
| Promon reconstruction | 78 | 14 | 24.9 min |

These columns cover different journeys. On the 15 waits shared by both Atlas versions, 13 were unchanged and two became longer. On six shared with Raftaar, the median was 60.0 minutes for Atlas and 15.6 for Raftaar. On three shared with reconstructed Promon, it was 67.5 for Atlas and 89.6 for Promon. Only two waits were comparable across all three. A missing sighting could hide an earlier bus. These samples are too small to rank the planners across Delhi.

[Wait intervals and missing results](transfer-waits.csv) · [How we checked each wait](../tools/transfer_waits.py)

## How we tested the new order

We set aside [168 new pairs of places and times](transfer-requests.csv), fixed the ranking rules and saved all four sets of predictions before checking the outcomes. These are new searches on dates we have used before. The set mixes shorter trips on busy lines, trips across the city and longer journeys. It is a stress test, so the averages need not match the experience of a typical commuter.

* We used 126 searches on 25–31 October 2026, including 21 before 4 a.m. Atlas could use pickup records through 24 October and the earlier four-day ride model.
* We used 42 searches on 22–24 November and 3 December. Atlas could use all of October. Recordings cover only part of each later day.
* We compared the [previous Atlas](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/ae3dc0d) with the same choices after applying the new order. We used the map defaults, including estimated walks and up to three changes. No planner received live updates during this test.
* We ran [Raftaar](https://github.com/gyanps/raftaar/tree/73ea13145f8aedebbfc03eed481d465eaa2b0c43) with its published data, which overlaps the October test dates. We ran [Promon](https://github.com/aoi01/transport-stack-hackathon-2026/tree/7bf81e2515930de00d97e2205192be6000e0c038) in its fastest mode with rebuilt history through 24 October, its simpler ride estimator and historical replay. Its original trained model was unavailable. Every Promon figure here refers to this reconstruction.

### What the GPS check measures

We allow the walk to the first stop and look for the first suitable bus we can identify there. For a complete journey we must follow the same vehicle to the exit on every ride, allow each transfer walk plus 90 seconds, find the next suitable bus and add the final walk. We stop when evidence runs out or after four hours. All walking times are estimates.

GPS usually gives a range of possible times. We use the midpoint for timing errors and count early and late errors equally. For a change, both ends of the range must agree that the passenger would be ready before the departure shown or both must put them too late. Otherwise we leave it unresolved. The other planners do not always give an exact departure for the next bus. We do not invent one.

## Check the results

[All results](transfer-results.csv) · [Frozen predictions](transfer-forecasts.jsonl.gz) · [Scoring code](../tools/transfer_risk_study.py)

Each search has four rows. The planner column identifies the previous Atlas (`old`), revised Atlas (`new`), Raftaar or reconstructed Promon. The risk counts on the old rows are retrospective checks. The old version did not use them to rank routes. Blank errors mean the records were insufficient. Times ending in `_s` are seconds. A negative signed error means the prediction was early.

From the repository root, with the [project dependencies](../README.md#run) installed, run the following commands to repeat the calculations on the published files.

```sh
python -m tools.transfer_risk_study --diagnostic summary docs/transfer-rechecks.csv
python -m tools.transfer_risk_study summary docs/transfer-results.csv
python -m tools.transfer_waits summary docs/transfer-waits.csv
python -m tools.transfer_waits explain
```

To repeat the route searches, run the planner locally with the checked-in data and no live feed. The command below compares the first journey, change history and ranking decision against the saved results for all 172 requests. Add `--sample` for the four earlier misses, every revised first choice and a sample of other requests.

```sh
python -m tools.check_transfer_forecasts --url http://127.0.0.1:8765
```

We kept the previous release’s list of choices for each new request and applied the same final ranking function used by the API. This isolates the effect of changing the order. The [saved forecasts](transfer-forecasts.jsonl.gz) contain the resulting first choices for all four versions. The SHA-256 of the uncompressed file before GPS scoring was `63abd398eb581d2346638e4c3016c94e10a7e74dd7cbdcff8c06efa18c5916b9`.

Repeating the GPS matching requires the [dated passage indexes](december-reproduction.md), including the private November and December recordings. The public files omit vehicle identifiers. Use new output filenames to preserve the original test.

```sh
python -m tools.transfer_risk_study score repeat.csv --saved docs/transfer-forecasts.jsonl.gz --october OCT_INDEX --november NOV_INDEX --december DEC_INDEX
python -m tools.transfer_risk_study --diagnostic score repeat-four.csv --saved docs/transfer-rechecks.jsonl.gz --october OCT_INDEX --november NOV_INDEX --december DEC_INDEX
python -m tools.transfer_waits score repeat-waits.csv --october OCT_INDEX --november NOV_INDEX --december DEC_INDEX
```

To check the four recommendations in a running planner, install Playwright and Chromium and run `python tools/check_transfer_risk_browser.py --url http://127.0.0.1:8765`.
