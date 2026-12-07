# Reproducing the December comparison

Start with the [registered questions](december-protocol.md), [requests](december-requests.csv), [results](december-comparison.md) and [input fingerprints](december-inputs.json). All requests use the Delhi offset. This experiment asks what the first printed bus recommendation would have implied using recorded bus movements.

## Public checks

From the Atlas root, Python 3.12 can check the published rows without the GPS archives or either running planner.

```sh
python tools/verify_december_panel.py
python tools/december_panel.py --json subgroup-results.json --summary rebuilt-summary.csv
```

The verifier reconstructs each frozen forecast in request order and checks all four hashes. It checks the time arithmetic, route and platform instructions, transfer readiness and deadlines on accepted legs. Checking whether the recording contained an earlier bus or a competing branch still requires the private passage indexes.

The [summary](december-summary.csv) checks for exactly one result per registered request per planner. Unpaired columns use each planner's own scoreable cases. In the previous Atlas and Raftaar rows, paired columns compare revised Atlas with the planner named on that row. Each comparison uses its own intersection of scoreable requests. The optional JSON includes each group's count of plans, walk evidence, unresolved outcomes, signed and absolute errors, within-ten-minute counts and comparable finish ranges. Choose a new output filename each time.

## Reading a row

[The case table](december-cases.csv) has four rows per request. `previous` is the earlier Atlas. `current` is the revised default. `opt_in` reruns it with estimates allowed across gaps in the walking map. `raftaar` is the native Raftaar planner. A blank plan means the first ordinary option contained no bus. A walk-only option is flagged separately. `sample=diagnostic` identifies the earlier 21 misses.

* `plan` stores the frozen instructions, timings, allowed route IDs and alternative exits. `other_exit_suggestions` counts separate suggestions excluded from that forecast. `transfer_walks` is in travel order and includes zero when a passenger stays on the same platform. `walk_s` excludes transfer allowances. Raftaar displays intermediate walks with a one-minute allowance. We remove it before applying the same 90 seconds per change to all planners. We retain Raftaar's printed overall forecast, including its native allowance and rounding.
* `walk_basis` describes the whole advertised choice. `at_platform` means no positive walking time. `mapped` uses the walking graph. `mapped_with_caution` includes a secondary map attachment, an inferred link to a crossing or a road segment without a mapped sidewalk. `estimated` includes an unverified link or Raftaar's distance model. Any such leg, even on an included alternative exit, marks the whole choice. None of these categories verifies pedestrian access on the ground.
* `trace` contains the evidence considered on each leg up to the first unresolved step. Its times are Unix seconds. The last entry may describe a rejected sighting. Only nonblank pickup or finish error fields count as scores. `status=complete` requires all advertised legs to be traceable under the selected route and exit. GPS can show a fix inside a stop area. The exact instant of entry is unknown. A pass inferred solely between distant fixes does not count here.
* `pickup_lo`, `pickup_hi`, `finish_lo`, `finish_hi`, `pickup_prediction_s` and `horizon_s` are seconds from the request. A finish adds the relevant final walk, which can extend past the end of the GPS recording. The forecast errors are signed seconds, prediction minus midpoint. A negative number means the planner predicted an earlier time. Blanks are missing evidence and never become zero.

## Rebuilding forecasts

Read the comparison tools and documents from the Atlas main branch. Keep three separate planner checkouts alongside it, each with its own unmodified assets.

* `../previous-atlas` uses [the earlier Atlas](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/fa1ae07cfd966430c7a702f0fc1634eb0bbe9871).
* `../frozen-atlas` uses [the revised routing snapshot](https://github.com/Shubhamjain752/delhi-bus-atlas-submission/tree/83d44fd0f742d673357b8415928b4bf2f126b8a0), including the matching platform walk index. Later changes to partial directions are outside this comparison.
* `../raftaar` uses [the published Raftaar planner](https://github.com/gyanps/raftaar/tree/46acff687c4e3da8068da7354db809bb56bdaf30).

Install the Atlas build dependencies and place the same official GTFS zip at the root of each Atlas checkout. Use Raftaar's dependencies for its command. Run from the main Atlas checkout.

```sh
python tools/register_december_panel.py ../previous-atlas rebuilt-requests.csv
python tools/freeze_december_panel.py previous ../previous-atlas runs
python tools/freeze_december_panel.py raftaar ../raftaar runs
python tools/freeze_december_panel.py both ../frozen-atlas runs
```

The registration command uses the old walking graph, the [prior coordinate list](december-exclusions.csv) and the previous comparison table. It regenerates the 192 fresh requests and appends the 21 diagnostics. The forecast commands verify the registered manifest hash. Each loads the assets in its own source checkout. The two revised arms can share one loaded map and still issue separate queries. The earlier default allows one change and 220 metres per transfer. The revised default allows three changes and 400 metres. The estimate arm adds `allow_estimated_walks=True`. These are whole-product comparisons. They cannot isolate the effect of a single change.

Each forecast command writes a ledger and its inputs to the runs directory. Resuming requires the same configuration, code, data and request prefix. Start a new directory for a changed model. The locally recorded hashes describe the exact input bytes. Text checkout settings can change source hashes. The request integrity check normalizes line endings.

## Replaying the recordings

This step requires the original private indices. The October inputs are daily `.npz` files for 25–31 October built by [the passage indexer](../tools/index_journey_gps.py). The December directory must include `2026-12-03.npz` from the local position recording and its `.json` receipt metadata. If you have the original 231 receipt-stamped packets, run `python tools/index_december_recording.py packets december-indices` to recreate those two files. The decoder keeps observations received within 90 seconds, then uses the October platform and track checks. Raw packets, vehicle identifiers and track identifiers are excluded from the public table.

```sh
python tools/december_panel.py --runs runs --atlas ../previous-atlas --october october-indices --december december-indices --csv rebuilt.csv --provenance rebuilt-inputs.json
```

The replay checks that the four forecast ledgers use the registered inputs, uses the earlier checkout's schedule and branch checker for all arms, reads the matching date's passage index and writes new files. Compare them with the published case table and input fingerprints. Earlier forecasting work and the limited December recording make this a retrospective comparison.
