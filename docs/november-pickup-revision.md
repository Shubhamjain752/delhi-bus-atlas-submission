# What changed for passengers in the November replay

> This study records an earlier version of Atlas. See the [December comparison](wait-comparison.md) for the current recommendation, the new Raftaar test and the repeat of Promon’s journeys.

On the **original 16 general searches**, the previous Atlas pickup forecast missed by **32.51 minutes** on average, against **8.76** for Raftaar. The revision produced a measurable pickup on 15 of those 16. On those **same 15**, the previous Atlas missed by **31.24 minutes**, revised Atlas by **12.69**, and Raftaar by **8.73**. At Chhatarpur the revision changed boarding platforms. The GPS recording saw a bus at the new platform without recording its approach, so the previous 51.50-minute miss drops out of this comparison. [Original case traces](pickup-case-traces.md)

## Which pickup forecasts became more accurate?

The 22–24 November 2026 replay covers 54 general searches and 120 busy corridors. Each comparison uses only the searches where both planners' first eligible buses could be identified. The two halves of each row can therefore have different cases. Errors are mean absolute minutes. The final column counts closer predictions.

| Search and information available | Previous → revised Atlas | Common searches | Revised Atlas / Raftaar | Common searches | Revised Atlas / Raftaar closer |
| --- | ---: | ---: | ---: | ---: | ---: |
| General, planning ahead | 22.22 → 9.08 | 25 | 10.16 / 9.03 | 20 | 10 / 10 |
| General, with live positions | 27.34 → 9.96 | 19 | 12.99 / 9.28 | 18 | 9 / 9 |
| Busy, planning ahead | 10.71 → 8.23 | 89 | 8.33 / 7.94 | 87 | 35 / 52 |
| Busy, with live positions | 14.64 → 7.54 | 80 | 8.17 / 7.91 | 88 | 38 / 50 |

Changing which bus the passenger could take made the largest difference. Of the 25 general planning-ahead comparisons with the previous Atlas, seven produced a different observed pickup. Their error fell from **37.49 to 1.64 minutes**. At INS Hostel the revised choice moved to Vishwa Vidyalaya and allowed a 237UP, cutting the error from 118.18 to 1.80 minutes. At Naveen Place it sent the rider to Bangali Colony for one of three lines, cutting the error from 70.18 to 1.63 minutes. On the 18 searches keeping the same passage, error fell from **16.28 to 11.97**. Both Atlas versions offered a bus on 43 of 54 general searches, against 53 for Raftaar. All offered a bus on all 120 busy searches. No general trip could be followed through to the destination under both planners' instructions.

## What the GPS showed on particular trips

* **PS Mayapuri → Payal Cinema, 22 November.** The previous Atlas recommended only the 753DOWN despite having no usable historical day for that choice. The revised planning-ahead answer offered eight lines serving both stops. Its 775EDOWN reached Payal Cinema at 14:52:24–14:52:35, at least **65 min 56 sec earlier** than the first qualifying 753DOWN at 15:58:31–15:59:26. Raftaar allowed the same 775EDOWN. With live positions, Atlas predicted its pickup at 14:36:32, inside the observed 14:36:17–14:36:50 interval. Raftaar's pickup forecast missed the midpoint by 4.64 minutes.
* **Chander Nagar / Tilak Pul → Janak Cinema, 22 November.** Both planners assumed zero access walk. Atlas's 12-line instruction allowed an 890DOWN at 14:42:00–14:42:22. Raftaar's four lines yielded a 740EXTDOWN at 14:59:17–14:59:39. Atlas offered an observed pickup at least **16 min 55 sec earlier**. Neither bus could be followed to Janak Cinema.
* **Guru Ravidass Marg → C Lal Chowk, 24 November.** Both planning-ahead recommendations allowed the same 433ASTL-KJDDOWN. GPS placed it at the destination stop at 17:53:58–17:55:04. Atlas predicted 17:55:00, **29 seconds** from the midpoint. Raftaar predicted 17:56:54, **143 seconds** away.

Across all **34** busy trips where both planners' ahead-of-time choices could be followed to the same final platform, 33 arrival intervals overlapped and Raftaar was clearly earlier once. With live positions, 31 of 33 overlapped and Raftaar was earlier twice. At **Nangloi → Peera Garhi Chowk**, for example, the revised ahead-of-time group omitted the 926DOWN. Raftaar's 926DOWN reached the common exit at least **8 min 20 sec earlier** than the revised group's 236DOWN. Revised Atlas still had the closer pickup estimate. Both final walks were zero.

## When did live positions help?

On the 90 busy pickups measurable with and without live positions, revised Atlas improved from **8.14 to 8.01 minutes**. Live was closer on eight, worse on eight and tied on 74. At Maharaja Surajmal Stadium on 22 November, revised live advice allowed 25 lines. Its 14:52:35 reference time was 18 seconds from the observed 929DOWN pickup. Scoring the named 938ADOWN line alone gave a **61.61-minute** error. The first qualifying 938ADOWN was a later run. Whether the specifically tracked vehicle served the platform between fixes remains unknown.

The largest live pickup regression against the previous Atlas was at **Sultanpuri Crossing on 23 November**. The old choice predicted a 982DOWN at 08:53:10 and GPS saw one at 08:53:28–08:54:01. The revision chose a direct six-line group also offered by Raftaar. Its first qualifying bus, a 943DOWN, appeared at 09:48:08–09:48:30. Pickup error rose from **0.58 to 47.82 minutes**. GPS covered the direct bus to Peera Garhi Chowk. The old journey required a transfer and its final arrival remains unknown.

On 26 comparable general pickups, live positions worsened the revised average from **11.79 to 13.70 minutes**. One case accounts for the increase. At **Kashmere Gate on 23 November**, a 901CLUP position at Delite Cinema was received at 08:47:44 before the 08:48 request. Live advice predicted 08:58:35 at the terminal. The same vehicle came within **45.4 metres** at 09:00:50, just outside the scorer's 45-metre radius. It then entered downstream Nityanand Marg at 09:02:18–09:02:51, where planning-ahead Atlas had predicted 09:02:30. A different 901CLUP produced the first qualifying terminal passage at 09:51:10–09:51:54. The **52.95-minute scored error** depends on the observation cutoff. The original vehicle may have served the terminal around 09:01. Whether a rider could board it there remains unknown.

We checked how sensitive this conclusion was to five metres. We replayed all 174 requests with a 50 m stop area, preserving every forecast, vehicle track, time limit and ambiguity check. The next-nearest platform on the 901CLUP was 227 m away when it passed Kashmere Gate. At 50 m the earlier run qualified and its pickup error was 2.07 minutes. Across the same 26 general requests, history averaged 10.27 minutes and live averaged 10.23. The claim that live made the revised general forecasts worse therefore depends on how closely a bus had to approach the stop to count.

| Revised Atlas, same requests scoreable under all four settings | Searches | History, 45 m | Live, 45 m | History, 50 m | Live, 50 m |
| --- | ---: | ---: | ---: | ---: | ---: |
| General pickups | 26 | 11.79 min | 13.70 min | 10.27 min | 10.23 min |
| Busy-corridor pickups | 87 | 8.17 min | 8.04 min | 6.83 min | 6.70 min |

The 45 m results remain the registered test. We chose 50 m after tracing the Kashmere Gate case. Both settings require the next competing platform to be at least 12 m farther away. Even a close pass leaves boarding unobserved. The alternate ledger includes every planner and every unscored request. With the original recordings, run `python tools/check_pickup_radius.py --recordings PATH --radius 50 --output result.csv`. A 45 m run checks every original score. [Results at both distances](november-pickup-radius.csv) · [Recording fingerprints](november-pickup-radius.inputs.json) · [Scoring code](../tools/check_pickup_radius.py)

This is a retrospective diagnostic. These dates informed the changes. Times are Delhi local time (UTC+05:30). The audit checked which position packets had arrived by each request, then scored the first observed **eligible** line after each modeled access walk, respecting any advertised transfer cutoff. The CSV also shows what happens if the passenger waits only for the named reference line. GPS can miss service. Walking, boarding and door-to-door arrival were not independently observed. [All 1,218 case records, including missing outcomes](november-pickup-revision-cases.csv) · [Paired results, input hashes and named observations](november-pickup-revision-audit.json) · [How the two planners choose buses](pickup-method.md)
