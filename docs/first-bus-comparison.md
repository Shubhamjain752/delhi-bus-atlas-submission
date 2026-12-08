# Which bus should I wait for?

**The main result.** On the final 108 searches, GPS could check all three planners on 36 pickups. The average miss was 12.8 minutes for Atlas, 14.8 for Raftaar and 17.3 for our reconstruction of Promon. The result changes when we narrow the question to the same boarding stop. Raftaar had the smaller average error there. Both other planners found more journeys.

[Final journey test](#did-the-final-pickup-forecast-work-on-fresh-journeys) · [Why the same stop can give different results](#why-the-stop-alone-did-not-explain-the-gap) · [The 16 walking gaps](#what-happened-at-the-16-stops-without-a-mapped-walk)

Two planners can send a passenger to the same stop and still disagree by an hour. One may tell them to wait for the 159. The other may suggest several buses, a different place to change, or a much longer wait for the very same bus.

We changed two decisions in Atlas. It now weighs the wait saved by taking another line against the extra time on board. It also checks far enough into the morning to recognise a long break in overnight service. The map shows the usual first pickup separately from the time needed to make a specific journey. If they disagree, check the connection before relying on the arrival shown.

## A different choice at Prem Bari Pul

At 9:11 a.m. on 26 October, the previous version suggested the direct 159 to Naraina Depot. It allowed less than two minutes for the bus. The first matching GPS record came about 44 minutes after the search.

Atlas now recommends taking the first of several lines to Wazirpur Depot and changing there. It allows about two and a half minutes for the first bus. GPS showed a matching line after about four minutes. The later connection remains unverified. This example helped us develop the change. We used other journeys to measure it.

## The same bus at Burari Crossing

At 12:38 a.m. on 26 October, all three planners chose the 254. Atlas used a 12:50 a.m. timetable departure. The first matching GPS sighting was around 4:27 a.m. Raftaar also expected the bus too early. The reconstructed Promon estimate was within two minutes.

We found the reason in our code. Atlas stopped looking through earlier days after three hours. On most comparable mornings the first report came later. A check covering a full day went too far and sometimes picked up the following night’s service. Atlas now checks eight hours. For this search it shows 4:34 a.m. as the typical first sighting and flags the earlier arrival as conditional on catching the earlier bus. This is a diagnosis of a known miss.

## Did the new advice work on other journeys?

We tested the bus choices on 228 new searches. For the itinerary’s first pickup, the average miss fell from 16.4 to 14.5 minutes across the 127 searches we could score for both Atlas versions. Ten improved, four got worse and 113 were unchanged. At Issapur the miss fell from 107 minutes to under a minute. At Sultanpuri it grew from five minutes to twenty.

The table below compares the time each itinerary uses. An error of ten minutes means the estimate was ten minutes early or late, on average. Each row uses only the searches where GPS could check both predictions.

| Comparison with revised Atlas | Shared pickups | Atlas | Other planner | Atlas closer |
| --- | ---: | ---: | ---: | ---: |
| Raftaar | 109 | 14.3 min | 13.6 min | 53 |
| Raftaar, same boarding stop | 70 | 15.0 min | 14.0 min | 33 |
| Raftaar, same stop and same listed lines | 14 | 41.1 min | 34.5 min | 6 |
| Reconstructed Promon | 99 | 14.0 min | 24.8 min | 61 |
| Reconstructed Promon, same boarding stop | 56 | 16.1 min | 19.6 min | 35 |

The dates matter. On the 78 shared October pickups Atlas edged Raftaar, 15.4 versus 15.7 minutes. On the 31 pickups shared across November and December, Raftaar was closer, 8.4 versus 11.6 minutes. The later recordings ended much sooner than a full day. A long wait could go unscored.

| First choice out of 228 | Bus plan found | Pickup we could check | Journey traced through the last bus |
| --- | ---: | ---: | ---: |
| Earlier Atlas | 193 | 135 | 22 |
| Revised Atlas | 193 | 136 | 22 |
| Raftaar | 227 | 155 | 28 |
| Reconstructed Promon | 227 | 142 | 39 |

The change helped the first pickup more than the final arrival. On 12 journeys we could follow for both Atlas and Raftaar, average arrival errors were 22.5 and 13.4 minutes. On 17 shared with the Promon reconstruction they were 19.1 and 24.5. None of the later Atlas trips could be traced all the way through. These small samples include assumed walks. [Counts by date group](first-bus-coverage.csv) · [All paired scores](first-bus-pairs.csv)

## Can we predict a wait if everyone has to use the same bus?

The 228 searches exposed the Burari miss. We then used 1,260 separate timetable questions to choose how far to look ahead. We set those aside and tested 2,520 more questions on 854 routes at 1,534 platforms. We excluded the route and stop combinations used to develop the check. Two thirds of the questions deliberately fall between midnight and 4 a.m.

Imagine standing at a specific platform with one line to catch. The timetable says it should come within the hour. We ask when GPS first recorded that line. Neither a shorter walk nor a different exit can help. For this test we compare the **wait calculations alone**. Raftaar contributes its frequency formula for the specified line. Promon contributes its historical wait function with reconstructed data. Neither gets to choose a journey.

| Same cases with a time from all three | Cases | Atlas | Raftaar formula | Promon wait function |
| --- | ---: | ---: | ---: | ---: |
| First sighting within eight hours | 1,163 | 41.4 min | 87.3 min | 42.9 min |
| First sighting within four hours | 1,091 | 32.9 min | 75.7 min | 29.4 min |

Atlas did better on long gaps. Promon did better when the bus appeared within four hours. Even the best average error is large. A late first report can mean the tracker missed an earlier bus. The test includes infrequent routes a passenger might avoid if free to change lines.

Across the wider set, GPS could check 1,890 of 2,520 questions within eight hours. Comparing our earlier three-hour calculation with the revised one, the average miss fell from 96.8 to 40.4 minutes. The middle error fell from 30.6 to 16.2 minutes. The revision helped 616 cases, hurt 177 and left 1,097 unchanged. Both calculations use the timetable if they have too little evidence. The remaining 630 questions had no unambiguous sighting within the limit.

[Fixed questions](overnight-pickup-requests.csv) · [Results by hour and method](overnight-pickup-results.csv) · [How to reproduce the wait test](overnight-pickups.md)

## Did the final pickup forecast work on fresh journeys?

We set aside another [108 requests](first-bus-follow-up.csv) for the last version. They include 42 overnight searches in October, 42 daytime or evening searches in October and 24 during the later recordings. Atlas returned 82 bus plans and supplied the separate historical pickup time on 79. GPS could check 58 pickups. On the 57 where GPS could check the historical estimate, its average error was 18.7 minutes. The time used by the itinerary missed by 20.1 minutes on those same cases.

The second Atlas column below uses the historical pickup estimate when available and the itinerary time otherwise. All three error columns are in minutes. The last column counts when that second Atlas estimate was closer, tied or farther from the GPS time. Each row compares the same requests.

| Other planner | Shared pickups | Atlas itinerary | Atlas pickup | Other | Closer / tied / farther |
| --- | ---: | ---: | ---: | ---: | ---: |
| Raftaar | 48 | 15.7 | 14.9 | 15.8 | 21 / 0 / 27 |
| Raftaar at the same stop | 22 | 18.9 | 17.7 | 14.6 | 12 / 0 / 10 |
| Raftaar after October | 11 | 9.0 | 8.2 | 8.6 | 5 / 0 / 6 |
| Promon reconstruction | 41 | 16.3 | 15.0 | 17.0 | 25 / 0 / 16 |
| Promon reconstruction at the same stop | 23 | 17.0 | 16.8 | 18.9 | 15 / 0 / 8 |
| Promon reconstruction after October | 9 | 6.4 | 6.7 | 26.2 | 7 / 0 / 2 |

The same-stop result is sensitive to one large miss. At Hanuman Mandir in Rohini Sector 24 on 30 October, Raftaar listed six first buses. The first matching line was the 919UP, about 11 minutes after the search. Atlas listed three lines and missed the 919UP. It allowed about 37 minutes to pickup. GPS took about 115 minutes to show one of those three.

Both planners could get the passenger to the first platform. They disagreed about a later change. Raftaar allowed about 2½ minutes of walking between two Rohini platforms. The path our map found was 2,230 metres, above the 400 metre transfer limit. Its final walk was 1,812 metres, above the default 1,600 metres. We need to check those street connections. The 919UP sighting alone cannot establish the shorter walk. This one case added about 76 minutes to Atlas’s error relative to Raftaar. The net gap across all 22 cases was about 70 minutes.

At Madhuban Chowk, both suggested the same night bus. GPS placed the first matching bus about 24 minutes after the search. Atlas estimated 45 minutes and Raftaar 78. Both overestimated the wait.

Atlas returned 82 bus plans, Raftaar 98 and the Promon reconstruction 107. We could follow only four shared journeys to their final stops. The average simulated arrival errors on those four were 10.3, 21.2 and 8.9 minutes respectively. Four cases are too few to rank door-to-door accuracy.

When the typical pickup is at least five minutes later than the itinerary needs, or would break the change, Atlas leads with the pickup time. It keeps the earlier journey visible in case the bus comes sooner. A remaining problem is finding and timing a complete replacement connection when the first bus is late. [Follow-up counts](first-bus-follow-up-coverage.csv) · [Paired results](first-bus-follow-up-pairs.csv)

## Why the stop alone did not explain the gap

In the earlier study we found 51 searches where Atlas and Raftaar chose the same boarding platform and GPS could check both pickups. Atlas missed the pickup by 18.8 minutes on average. Raftaar missed by 12.5. But the two planners often told the passenger to wait for different buses.

At Oxford School, Atlas suggested the 793 towards a change at Dhaula Kuan. It expected pickup about 12 minutes after the search. The first matching GPS record came about 134 minutes after the search. Raftaar suggested the D-070 for a different connection. It expected 37 minutes and GPS showed that line after about nine. Both predictions were off. The passenger following the second set of directions had a much earlier opportunity.

In ten of the 51 cases, the bus that matched Raftaar’s instructions was missing from Atlas’s list. Those ten accounted for about 297 of the 318 extra minutes of absolute error across all 51. This tells us where to look. We cannot attribute every minute to that one decision. Walking times, exit stops and connections also differed. Where both listed exactly the same lines, a separate set of ten cases, Atlas averaged 20.3 minutes of error and Raftaar 21.3.

The map still affects choices even when the first stop agrees. In 15 of those 51 cases, at least one later walk in Raftaar’s plan was missing from our map or over our limit. At Oxford School, Raftaar allowed just over four minutes for the walk and change from the D-070 to the 764 near Dwarka and another 2½ minutes to reach the 544 near Chirag Dilli. Atlas could map the first change but could not connect the second. It considered a much longer D-070 journey via Vikaspuri instead. The revised search still misses the useful connection here.

On the original 51 examples the revised itinerary reduced the average pickup error from 18.8 to 14.0 minutes. Raftaar averaged 12.5. Six Atlas predictions improved, two worsened and 43 were unchanged. This was a development check. One revised plan moved to a different stop.

## How the three planners decide which bus to wait for

**Raftaar** groups buses that run between the two stops. It starts with the fastest ride and adds a slower service if taking it could beat waiting for one of the faster ones. It adds up their hourly frequencies and adjusts the expected wait for irregular gaps. The route shown first is the most frequent member of that group. With too few recorded runs it scales the timetable using the share of scheduled service seen across the network. [Choosing lines](https://github.com/gyanps/raftaar/blob/73ea13145f8aedebbfc03eed481d465eaa2b0c43/raftaar/planner/journeys.py#L85-L127) · [Estimating frequency](https://github.com/gyanps/raftaar/blob/73ea13145f8aedebbfc03eed481d465eaa2b0c43/raftaar/planner/build.py#L35-L135)

**Earlier Atlas** could discard a bus if its scheduled ride differed by more than two to five minutes. That made little sense when the alternative was a half-hour wait. Another problem arose when Atlas picked a representative journey from days when both buses connected. On days with a long first wait the passenger could miss the connection. Leaving those days out can make the first pickup look too early.

**Revised Atlas** compares the extra ride with the wait avoided. It checks when the lines appeared together on earlier days, so two buses arriving side by side do little to shorten the wait. Where some trips turn back early, the passenger gets a separate instruction to check the destination. We exclude these extra lines from the main score.

The first stop now has its own estimate. Atlas checks several times around the end of the walk on comparable earlier days, including days when the second bus was missing. The first experiment used a three-hour check and withheld the time when fewer than half the checks saw a bus. The follow-up uses the middle wait among checks with a report within eight hours and shows how many days had evidence. A separate warning flags a change that would be missed at the typical pickup. The itinerary keeps a specific sequence of buses with times that fit together. [Waiting calculation](../transit/common_lines.py) · [Choosing a journey](../transit/boarding_history.py) · [Response fields](api.md#other-buses-from-the-same-stop)

**Promon** replays a proposed journey over earlier days, checks how often it finishes and can give extra time for a cautious passenger. It also has code to correct estimates after route selection, use earlier workings of a vehicle, and offer arrival deadlines and crowding preferences. Atlas already replays waits and checks changes. It lacks an equivalent fitted correction for the selected journey and the same breadth of passenger preferences. The useful next test is whether predicting a range for the whole connection helps people avoid missed changes. [Planner](https://github.com/aoi01/transport-stack-hackathon-2026/blob/4417c3c9089f76f28a95e2be3d7c3cfd17b5fb5b/src/tsh/planner.py) · [Wait model](https://github.com/aoi01/transport-stack-hackathon-2026/blob/4417c3c9089f76f28a95e2be3d7c3cfd17b5fb5b/src/tsh/waitmodel.py) · [Why the earlier counts of 406 and 38 differed](promon-verification-audit.md)

## What happened at the 16 stops without a mapped walk?

Raftaar could quote a time for all 16 because it multiplies straight-line distance by 1.3 and assumes 1.2 metres per second. Promon uses the same distance allowance at 1.25 metres per second. The local Promon reconstruction considered all 16 platforms, used six as its first choice and included eleven among its first three. These formulas cannot tell someone where to cross a road.

We checked the original 16 approaches against Atlas’s walking network and a separate search of the streets in the map extract. Neither found a continuous route under the crossing rules. Eight pairs were on disconnected pieces of the map. In five, the short link from an endpoint to the street failed the barrier check. In three more, at least one endpoint had no attachment within 65 metres. One of these also failed a barrier check. A missing connection can be a mapping error.

For example, Samachar Appartments is only about 42 metres from the test origin in a straight line. Raftaar allowed 48 seconds. Atlas could not establish a crossing. The version tested here listed these platforms separately and asked passengers when they could reach them. The [new planner](connection-study.md) estimates the walk automatically and flags the uncertainty. The scores on this page still describe the earlier version. [Inspect each approach](first-bus-walks.csv) · [Walking rules](walking.md)

## How to repeat the test

The [228 requests](first-bus-requests.csv) were fixed before scoring. We used new pairs on familiar dates. There are 168 on 25–31 October, 36 during the 22–24 November recordings and 24 on 3 December. The October sample includes 28 after midnight. Atlas uses 1–24 October history for the October requests and all of October for the later ones. No planner received live positions. This measures retrospective forecasts. We chose the route comparison rules before scoring these searches. We then used the Burari miss to improve the independent pickup clock. The 108 follow-up requests test that later change.

We ran the public Raftaar bus planner with its released data. Its older and newer checkouts returned the same first bus plans across the panel. Its training data overlaps the October dates. The later recordings avoid that overlap but cover only parts of four days. For Promon we used its public planner, earlier reconstructed history through 24 October, the simpler travel-time estimator and the fastest setting. We could not reproduce the original fitted model. Results labelled Promon here apply only to that reconstruction.

For each recommendation we allow the planner’s own walk, then look for the first eligible GPS passage at the platform. We use the midpoint of the interval in which it passed. The same checks on direction, onward service, branch ambiguity and a 90-second allowance at changes apply to every planner. We stop after four hours or at the end of the recording, whichever comes first. If we cannot identify a passage, we leave the score blank. A missing report can hide an earlier bus. To reconstruct a finish we also need the same bus at the exit of each ride. GPS never establishes that a passenger got on. The first and last walks are estimates.

Run the [existing setup](../README.md#run) with the build dependencies. The [earlier comparison guide](december-reproduction.md) explains the passage indexes and external planner data. The November and December indexes require the original private packets. For each recorded date use `python -m tools.index_december_recording RECORDING_FOLDER INDEX_FOLDER --day YYYY-MM-DD`. Keep predictions separate from these files.

```sh
python -m tools.pickup_comparison forecast atlas.jsonl
python -m tools.pickup_comparison forecast previous.jsonl --checkout ../atlas-c0366b2
python -m tools.pickup_comparison forecast raftaar.jsonl --planner raftaar --checkout ../raftaar
python -m tools.pickup_comparison score atlas.jsonl scores.jsonl --october OCTOBER_INDEX --november NOVEMBER_INDEX --december DECEMBER_INDEX
```

Repeat the last command with distinct filenames for each planner. The previous checkout needs the same prepared data. The comparison uses the first bus itinerary in the default map order. A walk-only result does not count as a bus plan. Keep requests with no plan in the denominator. To compare two forecasts, join on request ID, keep cases with both errors present, take absolute seconds and average before dividing by 60. The [paired results](first-bus-pairs.csv) report the size of each comparison.


For the 108 later searches add `--follow-up` to both the forecast and scoring commands. In the paired files, “itinerary” is the pickup used in the journey. “Typical” is the independent historical estimate from that experiment. “Typical or itinerary” fills in missing estimates with the itinerary time. “Finish” is the simulated arrival at the destination. “Atlas with conditional lines” is a separate sensitivity check that also allows branches requiring a destination check.

To isolate wait prediction on someone else’s journey, run `python -m tools.pickup_comparison fixed-wait raftaar.jsonl clocks.jsonl`. This holds the walking time, platform and lines fixed. On the first panel the three-hour Atlas estimate was available on 152 of Raftaar’s 155 scored pickups. It averaged 13.4 minutes of error against 15.9 for Raftaar on those exact plans. On 138 reconstructed Promon pickups, the errors were nearly identical at 26.83 and 26.86 minutes. These checks change only the prediction. They do not change which bus a passenger would take.
