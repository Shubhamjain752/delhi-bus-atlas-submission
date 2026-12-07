# Does choosing the bus and the exit together save time?

This report describes the earlier December planner at `fa1ae07`. The [new comparison](december-comparison.md) tests the revised walking map and journeys with up to three changes.

Atlas improved its pickup estimates slightly. We found no evidence of a faster trip overall. Raftaar returned more routes and predicted more pickups accurately. Atlas had a small advantage on average arrival error, but Raftaar was closer on more individual journeys.

### The same 216 new searches

| What we could check | New Atlas | Previous Atlas | Raftaar |
| --- | ---: | ---: | ---: |
| Returned a bus plan | 194 | 194 | 211 |
| GPS supported a first pickup | 139 | 138 | 155 |
| GPS supported a simulated finish | 46 | 46 | 50 |

The rows below compare only requests we could score for **both** planners in that row. Error means the average number of minutes early or late, counting both equally. Smaller is better.

| Comparison | Trips | New Atlas | Other planner | Closer forecasts, Atlas / other / tied |
| --- | ---: | ---: | ---: | ---: |
| Pickup against previous Atlas | 138 | 14.20 | 14.53 | 7 / 5 / 126 |
| Finish against previous Atlas | 44 | 14.94 | 14.92 | 0 / 2 / 42 |
| Pickup against Raftaar | 122 | 14.73 | 14.52 | 51 / 71 / 0 |
| Finish against Raftaar | 32 | 13.96 | 14.40 | 12 / 20 / 0 |

**Which route got there sooner?** Against Raftaar, Atlas finished earlier on three trips and later on three. The other 26 time ranges overlapped. Raftaar finished about 26 seconds earlier on average using the middle of each range. On 31 of those 32 requests both planners chose direct buses. This tells us little about changes. Against previous Atlas, all 44 comparable finishes coincided.

Atlas had a smaller average arrival error than Raftaar by 26 seconds. Raftaar had a smaller median error, 8.13 minutes against 8.80. A few large misses can change the average. Neither result establishes that one planner gets people home faster across Delhi.

### Where each planner helped

* On 28 October at 12:39 p.m., both planners could use the same line from Mata Dhankaur Public School. Atlas chose Mitraon Valmiki Mandir, at the destination. Raftaar chose Mitraon School with nearly five minutes to walk. The simulated finishes were about 12:56 and 1:01 respectively.
* Two minutes later, in a different search, Raftaar kept the passenger at Pitampura CD Block. GPS put a suitable 971 there within 18 seconds. Atlas had that stop second and recommended walking four minutes to AP Block. It expected that walk to save about two minutes overall. Instead the simulated finish was around 1:08, about 15 minutes later than Raftaar’s. After scoring, we added a reminder to check for a bus already boarding before walking away when a listed direct alternative from the starting stop shares a line and exit. This changes the directions only. We gave it no credit in the scores.

### Why the gain was small

The new search changed the first set of instructions on 22 trips. It changed the boarding platform on just one. Sixteen first choices offered different exits depending on the bus. Among the 12 with comparable pickups, average error fell from 9.44 to 7.44 minutes. GPS showed an alternative exit line arriving first in three cases. Only two could be followed to the exit.

Raftaar combines service frequencies during its search. Atlas relies on observed waits at specific platforms and checks the walk on a street map. On the 24 comparable pickups where they chose different platforms, Atlas was closer on average (11.22 versus 17.68 minutes). On 98 with the same platform, Raftaar was closer (13.74 versus 15.59). The next question is which lines passengers should accept at the same stop and how long they usually wait for that group.

Raftaar offered a bus on 21 requests where Atlas had none. Six of those itineraries used two changes, beyond the one-change limit in that release. We checked the other 15 against the Atlas walking map. Every one had a first or final walk Atlas could not route to the platform Raftaar chose. This explains why Atlas could not copy those journeys. It does not tell us whether a pedestrian could make those walks in person. Atlas alone found a bus on four requests. [What we found in the 15 walks](walking.md#why-the-planners-disagreed-on-15-journeys) · [Repeat the walking check](../tools/check_joint_walks.py)

**After midnight**, Atlas returned 14 of 18 plans and Raftaar returned 17. Only four finishes could be compared. On 3 December, the date outside both planners’ October history, Atlas was slightly closer on average for 30 matched pickups (17.30 vs 17.48 minutes). Only six finishes could be compared. These samples are too small for a general claim.

## Why the old search missed a useful bus

Imagine waiting at a stop where two lines can get you home. One stops outside your door. The other leaves you a five-minute walk away. If their rides take the same time and the second bus comes ten minutes sooner, it gets you home five minutes earlier.

Atlas used to estimate the wait for lines that shared an exit. It could show a different exit after choosing a direct journey. That meant a platform with several good lines could look worse than one with a single infrequent bus.

Atlas now compares those possibilities while choosing the platform. At each stop it finds a suitable exit for each line, tries different lists of buses and estimates when the first bus on each list would get you to the destination. It does the same for the last ride after a change. The map lets you select the bus that arrives and see where to get off. [Search method](technical-note.md#choosing-a-platform-and-an-exit-together) · [Implementation](../transit/boarding_history.py) · [API example](api.md#when-different-buses-need-different-exits)

### A mistake that changed the design

On 26 October at 5:30 p.m., the previous version suggested a change from the 984ADOWN to the 174BDOWN for Haidarpur Water Works. Its first pickup at Kapil Vihar came from the timetable. The first matching bus in the recording appeared just after 7:34 p.m.

A direct 891UP from DTC Apartments required 2 minutes 27 seconds more walking. GPS had recorded a usable bus on all 17 comparable weekdays. Atlas had already found that option, but a two-minute limit on extra walking kept it in second place.

Recommended now allows up to five extra minutes on foot in this situation if the direct bus appeared on at least 80% of comparable days and the journey stays within 10% of the original time. The 891UP comes first. Its predicted pickup was 5:43:30 p.m. GPS placed it at the stop between 5:35:47 and 5:35:58. We lost the trace before the exit, so we cannot say how early it finished. Earlier buses could also be missing from the record.

We used this day to change the rule and excluded all 54 of its searches from the final comparison. [Try that search](https://iitboys-delhi-bus-atlas.vercel.app/journeys?from=28.699602%2C77.134723&to=28.721249%2C77.140396&depart=2026-10-26T17%3A30&preference=balanced&limit=5)

## Atlas on Promon’s published requests

We ran the new Atlas on all 801 inputs. We used [Promon’s published evaluation](https://github.com/aoi01/transport-stack-hackathon-2026/tree/7bf81e2515930de00d97e2205192be6000e0c038/experiments/p1_passages/results_v3truth) for their side. We did not retrain their model. [Every Atlas result](promon-joint.csv)

| Planning ahead | New Atlas | Promon, as reported |
| --- | ---: | ---: |
| October finishes each team could score | 38 of 600 | 406 of 600 |
| Average error on those finishes | 37.16 min | 23.19 min |
| Within ten minutes | 14 of 38 (36.8%) | 43.6% |
| November requests with a route | 184 of 200 | 200 of 200 |
| Direct first choices in November | 16 | 71 |

Promon reported a smaller error and much wider coverage. The averages use different journeys and different rules. For example, Promon can extend some traces near a terminal. Atlas requires the same bus to be observed at the exit. We cannot count individual wins against Promon. Atlas found a plan on 524 of 600 October requests, but we could follow only 38 to the end.

Compared with the [previous Atlas run](promon-december.csv), the 35 October finishes both versions could verify were unchanged. Three additional finishes brought the new average up. On 327 comparable pickups the average error rose from 31.53 to 31.61 minutes. Five predictions got worse. The rest were unchanged. This longer set gives us no evidence of an improvement.

The final input was Promon’s Kashmere Gate to Nehru Place example. Atlas predicted 9:39 a.m. and Promon predicted 9:52 a.m. We have no measured arrival for that comparison.

## How we checked the advice

We froze each planner’s first bus recommendation before matching it to later bus movements. The planners used history without live positions. This is a retrospective simulation. The dates had appeared in earlier work. We selected new pairs of places and kept the final requests separate from the example that changed the rule.

| Delhi dates in 2026 | Start times | Searches | Use |
| --- | --- | ---: | --- |
| 26 October | Morning and evening | 54 | Development only |
| 28 October | Around 12:30 p.m. | 54 | Test |
| 30 October | Around 6 p.m. | 54 | Test |
| 31 October | After midnight and around 1 p.m. | 54 | Test |
| 3 December | Around 6:10 a.m. | 54 | Test |

Two thirds of each group came from frequently scheduled corridors. The rest came from a wider sample of trips. We drew requests from the timetable and walking map, excluding earlier local comparison pairs and the Promon requests. The seeds were 8403127 for the initial three dates and 4170253 for the additional midday and evening dates. This mix favours short trips on busy lines. It does not represent all Delhi passengers.

For October, Atlas used boarding history through 24 October and the earlier ride estimates from 10–13 October. December used all of October. Raftaar ran with its published assets, which may include October test dates. December is the cleaner comparison by date. Each planner used its own walking estimates. Atlas used Recommended with at most one change. Raftaar used its usual first option. The result measures the combined effect of route search, walking assumptions and time estimates.

1. Allow the predicted walk to the platform. Find the first recorded bus on an allowed line that could serve the exit in the right direction.
2. Bracket its passage between the last GPS report outside the stop and the first inside. If we cannot establish the order, the approach or the branch, leave the result unresolved. We never skip a poorly tracked first bus to score a later one.
3. Follow that same vehicle to the exit for its line. At a change, add the transfer walk and 90 seconds. Respect any boarding deadline issued for that line. Search for up to four hours, ending sooner if recording stops.
4. Add the predicted final walk. Use the midpoint of the resulting time range to measure the size of the forecast error. Count an earlier finish only when the two ranges do not overlap. Report missing observations separately.

GPS cannot confirm that the passenger boarded or that a walk took exactly as long as predicted. An untracked bus could have arrived earlier. A small error means the forecast was close to the simulation. A passenger may still have reached the destination sooner on a different route.

## Check the numbers

[All requests and results](joint-comparison.csv) include the development cases. The time ranges and signed errors are in seconds. Ranges start at the requested departure. A negative error means the prediction was early. The plan names one representative bus. The instructions list the permitted route IDs and alternative exits. Actual lines identify the route IDs of accepted sightings. Blank times mean the evidence ran out. The file contains no vehicle IDs.

Run `python tools/compare_joint.py` to calculate the paired scores from the public table. The [file hashes](joint-inputs.json) identify the original local inputs and frozen predictions. To recreate the forecasts, install the build dependencies, prepare separate checkouts of [previous Atlas](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/eb1c018) and [Raftaar](https://github.com/gyanps/raftaar/tree/46acff687c4e3da8068da7354db809bb56bdaf30) with its published assets, and use the commands below from the current Atlas checkout. Use Raftaar’s environment for its command. The last step requires the original dated GPS passage indexes, including the local 3 December recording. Those raw records are outside this repository.

```sh
python tools/freeze_joint.py joint_base ../previous-atlas runs
python tools/freeze_joint.py joint_final . runs
python tools/freeze_joint.py raftaar ../raftaar runs
python tools/compare_joint.py --forecasts runs --october october-indexes --december december-indexes --csv rebuilt.csv
```

For the Promon requests, use the [forecast and scoring instructions](promon-journey-times.md) with this checkout and export the results with [the comparison tool](../tools/export_promon_comparison.py). The earlier [204-search study](wait-comparison.md) used a different sample. Its averages cannot measure improvement on this panel.
