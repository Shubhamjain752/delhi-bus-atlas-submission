# When is it worth walking to a different bus stop?

At 7:36 p.m. on 25 October, someone leaving near Sarai Rohilla had two choices. The old planner sent them to Sarai Rohilla Flyover. The revised planner suggested Sarai Basti, about a minute and a half more walking in total. It expected a bus eight and a half minutes after the passenger set out. The first matching GPS sighting put the pickup about 13 minutes after the start. At the original stop, the first match was about 86 minutes after the start. Trackers can miss buses. We could not establish the full arrival time for either choice.

We tested whether this kind of change helped across Delhi. The biggest improvement was in the small set of journeys where Atlas changed the boarding stop. The overall improvement was modest. Raftaar still finds more journeys and predicts pickups more accurately on the requests we can compare.

## What changed for passengers

The old search usually stopped at a 1.1 km walk once it found any bus. That was our design choice. It meant a nearby slow service could hide a useful stop farther away. An extra two minutes of walking could also rule out a better supported pickup.

* **Both ends of the journey now count from the start.** Atlas checks mapped approaches and exits up to 1.6 km away even when a closer stop works. Change *Walk at each end* on the map to search up to 2.5 km or set a shorter limit.
* **More connections get considered.** A blocked walk from one alighting stop no longer eliminates another way to reach the same onward bus. Atlas compares feeder lines before cutting the list. It still limits the number of transfers it checks in detail.
* **A small change in departure time can reveal a risky connection.** Atlas repeats the journey around the requested minute on earlier weekdays or weekends. It compares the total time including walks and waits, then favours less walking among close options. The passenger can still sort by earliest predicted arrival.
* **A very short wait needs evidence.** If a line rarely appeared in the first half hour, Atlas checks whether another option would work better if the wait lasted that long. It explains the uncertainty and keeps the original bus available when there is space.
* **A street map can be incomplete.** When Atlas cannot verify a walk to a nearby direct bus within the limit, it can show the departure separately. The passenger decides whether they can reach the stop. These suggestions do not count as complete journeys.

[How the comparison works](technical-note.md#choosing-between-close-arrivals) · [API fields and limits](api.md#comparing-boarding-stops) · [Search code](../transit/router.py) · [Historical comparisons](../transit/platform_comparison.py)

## What happened on 168 new searches

We fixed the list of places and departure times before running the planners. Each of seven October dates has 24 requests, including four shortly after midnight. We had used these dates before. The pairs of places were new. Atlas used earlier October history for this test. No planner received a live feed during the comparison.

For each first choice, we allowed the walk to the stop, then looked for the first matching bus in later GPS records. At a change, the next bus had to arrive after the ride, the transfer walk and a 90-second allowance. A complete simulation needs evidence through the last bus stop. Walking time is always estimated.

| First recommendation | Bus journey found | Pickup with GPS evidence | Complete simulation |
| --- | ---: | ---: | ---: |
| Previous Atlas | 139 | 90 | 13 |
| Wider search and comparison around the requested minute | 139 | 101 | 14 |
| Revised Atlas, including the check on short waits | 139 | 103 | 15 |
| Raftaar | 165 | 119 | 20 |
| Local reconstruction of Promon | 164 | 101 | 21 |

The two Atlas versions returned a bus journey for the same 139 requests. The new version changed the boarding stop on 21. GPS could check both pickups in eight of those. Seven estimates improved and one got worse. Average error on those eight fell from 22.8 to 5.0 minutes. The revised bus came earlier in four of the eight simulations. A more accurate forecast can also tell someone to expect a longer wait.

Across all 139 plans, the new choice added walking in 23 cases and reduced it in seven. The average increase was 1.4 minutes. After midnight Atlas found 15 of 28 journeys, the same number as before. GPS supported six pickups, up from four. The four that could be checked in both versions had unchanged errors.

### How far off was the first pickup?

We measured the difference in minutes between the predicted pickup and the midpoint of the first matching GPS time range. Early and late errors both count. Each row uses only the same requests for the two planners named in that row. The sample changes between rows.

| Compared with revised Atlas | Shared pickups | Average Atlas error | Other error | Atlas closer / other closer / tied |
| --- | ---: | ---: | ---: | ---: |
| Previous Atlas | 89 | 22.1 min | 23.4 min | 11 / 10 / 68 |
| Raftaar | 87 | 21.8 min | 16.2 min | 38 / 48 / 1 |
| Local Promon reconstruction | 77 | 19.2 min | 21.2 min | 45 / 31 / 1 |

On the 89 shared Atlas pickups the median error fell from 4.6 to 4.2 minutes. A few large misses still pull the average up. The new average was lower even when we left out each date in turn. At Sai Baba Mandir on 27 October the change hurt. Both plans used the same stop, but the pickup error grew from 1.4 to 18.2 minutes.

On the 60 pickups that all five versions could score, the average errors were 12.6 minutes for Raftaar, 21.3 for the local Promon reconstruction, 22.5 for revised Atlas and 22.8 for previous Atlas. The comparison with Promon depends on which trips can be checked. We used its published planner with a rebuilt history and its simpler ride estimator. Its original fitted model was unavailable. Raftaar's released data includes these dates. This test cannot establish a general winner.

### Did passengers reach their destination sooner?

We have no rider measurements. Only ten complete simulations could be checked for both Atlas versions using the stricter GPS rule. Their arrival errors were unchanged. In a second check we allowed the local Promon reconstruction to infer more of the journey between GPS reports. On 74 shared simulations the average arrival error fell from 18.8 to 18.3 minutes. That extra coverage depends on assumptions about missing observations.

## Revisiting the original 37 boarding disagreements

[The earlier study](december-pickups.md) found 86 comparable pickups. The planners chose different stops on 37 of them. Those cases contributed about 85% of the **difference between the two average errors**. Several very large misses drove that figure. A change of stop often also changes the bus and transfer.

We revisited all 37. The walking map put 12 of Raftaar’s stops within the old limit, five more within the new default, and four beyond it. It had no connecting path to the remaining 16. Distances alone cannot establish that someone could catch a bus.

GPS could score the revised choice on 33 of the 37. On those same 33, average pickup error fell from 28.3 to 20.9 minutes. Raftaar averaged 18.9. Seven Atlas estimates improved, eleven got worse and fifteen were unchanged. Four revised pickups could no longer be checked. We used these cases during development, so the separate new searches above are the better test.

| Original problem | What changed | Absolute pickup error, old to new |
| --- | --- | ---: |
| Uttam Nagar, 26 October | The stop stayed the same. The 740 alone appeared on zero of 17 comparable dates in the half hour after the walk. Including the 753 raised that to one date. The new group had sightings on all 17. Both original lines remain available. | 144 to 3 min |
| Ambika Vihar, 28 October | Atlas chose a longer walk to Paschim Vihar. | 180 to 11 min |
| Trilok Puri, 25 October | Atlas switched to the 359 but used a different platform from Raftaar. The first matching report there was still much later. | 207 to 150 min |

An earlier unrecorded bus could make any of these differences smaller. We could not verify the full new journeys in these three examples.

The next question is which services to trust **at the same stop**. On the new requests, Atlas and Raftaar used the same boarding platform on 51 of 87 comparable pickups. Atlas still averaged 18.8 minutes of error there against Raftaar’s 12.5. At Andheria Bagh More, for example, Atlas suggested the 715A and missed by about 97 minutes. Raftaar suggested the 715 and missed by less than a minute.

The wider search also costs time to run. The first local run took about six seconds per request at the median, up from about two and a half. Machine load varied. These are local observations. We have no equivalent latency test under public traffic.

[Coverage by time of day](boarding-stop-coverage.csv) · [Matched results, including wins and losses](boarding-stop-pairs.csv)

## Repeating the check

The [request list](boarding-stop-requests.csv) uses the December sampling procedure with seed 712202655. We excluded earlier pairs, including the preceding October comparison. The list was fixed locally. The second change to the treatment of sparse pickups came from revisiting Uttam Nagar while the new evaluation was running, before reviewing the candidate scores. The first day's scoring process had already run. Treat the results as a retrospective comparison.

Use the [same dated passage indices](december-reproduction.md) for both forecasts. The repository includes the timetable and prepared Atlas model. Rebuilding the observation indices requires the original GPS archive. From the repository root, run the following with Python 3.12 and the build requirements installed. Use a separate checkout of [the previous version](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/c2d0b9f) for the baseline.

```sh
python -m tools.boarding_stop_panel forecast current.jsonl
python -m tools.boarding_stop_panel forecast previous.jsonl --checkout ../previous-atlas
python -m tools.boarding_stop_panel score current.jsonl october-indices current-scored.jsonl
python -m tools.boarding_stop_panel score previous.jsonl october-indices previous-scored.jsonl
python -m tools.boarding_stop_panel compare current-scored.jsonl previous-scored.jsonl
```

The same forecast command accepts `--planner raftaar --checkout ../raftaar` with Raftaar’s dependencies and prepared data. The supplied scorer implements the stricter check. The additional reconstruction needs separate Promon processing. [Original comparison procedure](december-reproduction.md) · [Why GPS checks differ](promon-verification-audit.md)
