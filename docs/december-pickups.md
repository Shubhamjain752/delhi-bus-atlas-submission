# Where Atlas lost time at the first stop

On 86 new searches, bus GPS gave us a pickup time range for both planners’ first choices. Raftaar’s estimate was closer 53 times. Atlas was closer 33 times. The largest differences occurred when the planners sent the passenger to different stops.

| What the planners picked | Searches | Average Atlas error | Average Raftaar error |
| --- | ---: | ---: | ---: |
| Same platform, line and GPS time range | 36 | 13.20 min | 13.73 min |
| Same platform, different line or time range | 13 | 18.38 min | 12.98 min |
| Different platforms | 37 | 26.25 min | 18.38 min |
| All comparable pickups | 86 | 19.60 min | 15.62 min |

The error is the difference in minutes between the predicted pickup and the middle of the GPS time range, counting early and late misses equally. GPS can miss earlier buses. We do not know how long a passenger actually waited. The first row matches stop, line and interval without identifying a particular vehicle.

## Three large misses

On **25 October in Trilok Puri**, Atlas kept the passenger at the school stop for the 307DOWN. It expected a pickup just over two minutes after departure. The first qualifying sighting was about 209 minutes after departure. Raftaar allowed a nine-minute walk to Block 13 and offered eight lines. Its first qualifying pickup was about 18 minutes after departure. Atlas could not map that walk within 1.6 km.

On **26 October near Uttam Nagar**, Atlas offered two lines. Raftaar offered ten from A1 Janakpuri. The first qualifying pickups came about 150 and four minutes after departure respectively. Atlas could not map the approach to A1 Janakpuri within 1.6 km either.

On **28 October near Ambika Vihar**, Atlas could map the walk to Raftaar’s stop at Nihal Vihar Xing. It measured 1,262 m, beyond the usual 1,100 m search. Even with our longer walk of about 17 minutes, the passenger could have reached the platform before the sighting about 31 minutes after departure. We could not follow that bus to its exit. The better pickup alone does not establish an earlier finish.

All three Atlas choices used the timetable for the first ride. Together these three misses account for more than the net error gap, because other cases went in Atlas’s favour. We kept all of them in the score. A long gap in GPS is a reason to investigate the prediction and tracking coverage. It does not establish a three-hour wait or a cancellation.

## Where Atlas did better

After midnight, we could check both pickups on only five requests. Atlas was closer on all five. In one search at 12:49 a.m. on 31 October, Atlas offered four lines from Gupta Market. GPS placed a qualifying bus there about 21 minutes after departure. Atlas had allowed 19½ minutes. Raftaar offered one line from Mool Chand Hospital and the first qualifying sighting was much later. We could not establish either full arrival.

Across the 13 comparable pickups on 3 December, Atlas had a smaller average error of 12.52 minutes against 17.21. Raftaar was closer on seven of the 13. A few large misses can move the average considerably.

## What a better search needs to do

We tried mapping the walk to Raftaar’s stop in all 37 cases with different boarding platforms. Even allowing up to 1.6 km, Atlas could only map 17 approaches. In 16 of those the passenger could have arrived by the start of the recorded pickup interval at the modelled pace. One walk would have taken too long. The other 20 need a map or access check before we can recommend that platform with directions.

The next experiment should compare the chance of a long wait across reachable stops, including stops a little farther away when the nearest service runs infrequently. A useful result would show how often the extra walk led to an earlier finish. These 86 examples have now informed that idea, so it needs a different test set.

[Every paired pickup](december-pickups.csv) · [Full test](december-comparison.md) · [Walking investigation](known-walks.md)

Run `python tools/check_pickup_gap.py check.csv` on the published data to repeat this breakdown. Times in the CSV are seconds from the requested departure. Signed errors are negative when the planner expected an earlier pickup. The walk check is an analysis after the trip. It only checks access to the boarding stop.
