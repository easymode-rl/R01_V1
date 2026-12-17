# When two perfect scores hide different behavior

*December 13, 2026 · R01 research receipts #3780–#3782 · Isolated experiments*

R01 produced two eight-cell recurrent controllers, A31 and A35, that each scored **400/400** in the same election. A31 appeared first. Role #12, the recurrent comparator, keeps its incumbent on a tie. It selected A31.

The difference became visible when we changed what happened **before the first informative reply**. A31 sometimes asked for a second probe during a wait. It also picked the wrong slot on a legal two-sample input with no wait. A35 succeeded in both cases.

## Replay the difference

From the repository root with Python 3.12, run

```powershell
python -m pip install -r requirements.txt
python -B run_demo.py first_response
```

The [replay](../demos/first_response.py) loads the [two frozen controllers and ten recorded menus](../demo_data/first_response/). Each controller sees a goal bit and the low bit of the first symbol of each offered probe. It requests one probe. The harness returns the recorded raw replies from two candidate circuits for that probe. On a marked sample, the correct slot is the one whose reply matches the goal. The latest mark applies when the opening signal arrives.

The first eight menus cover all goal and descriptor combinations. Both controllers give the correct answer on all eight. The last two are deliberately selected examples that distinguish them.

| Offered probes | Change | Required slot | A31 | A35 |
|---|---|---:|---|---|
| `[3]` and `[2]` | One blank before the reply | 1 | Repeats the request | 1 |
| `[1,2]` and `[0,3]` | Two samples, no blank | 0 | 1 | 0 |

For the second example both controllers request probe 0. The two slots return `(0,0)` on the first sample and `(0,1)` on the marked second sample. The goal is 0. Here is the entire recurrent state, packed into one byte after each tick.

| Controller | Request | Sample 1 | Sample 2 | Open |
|---|---:|---:|---:|---:|
| A31 | 72 | 6 | 28 | 7 |
| A35 | 76 | 4 | 30 | 13 |

At opening, bit 0 signals commitment and bit 1 gives the selected slot. Both commit. State 7 selects slot 1 and state 13 selects slot 0.

**A passing replay means all 20 state traces match the native records**, including both A31 errors. The harness checks the frozen weights and fixture hashes, executes the recurrent cells, then compares the recorded states and grades the action. The demo uses recorded sensor replies. It does not train candidates, reproduce the election, simulate the downstream children or rerun the full product proof.

## How the research rules changed the next test

1. **Check the old behavior.** In #3780 the winner repaired 16 goal-1 contexts and lost 52 goal-0 contexts. Its native total fell from 344 to 308 out of 360. An unelected finalist, N3, passed all 360 for either offered probe. The 400-case score had hidden the difference.
2. **Change one part of the election.** In #3781, researchers compared three decks on the same candidate pools. Two revised decks replaced the same 96 positions. Both returned the same winners in all three fresh pools. Each winner passed all 360 native contexts. Neither revised deck established an advantage over the other.
3. **Check what the controller can actually observe.** A forced alternate probe exposed three errors. At the recorded introduction, the controller requested an option whose first symbol had low bit 1. The forced input began with 2, whose low bit is 0. That exact failure could not happen under its own request. Expanding the legal prefixes uncovered the two genuine failures above.

## What was proved

A context fixes a source pair, menu, goal and ordering. The verifier explores legal continuations from a first marked divergence, including subsequent observations, marks, waits and the choice to open. A correct answer on one example is much weaker than correctness at every reachable opening.

In #3782 the researchers expanded the prefix search across 17 development pairs and 16 configurations per pair. Exact joint enumeration finished for 256 of 272 configurations. The remaining 16 hit resource limits. A separate check covered all 272 by allowing extra continuations of the requested word after the first mark, even if the unused option could no longer complete the same schedule. Proving success over this larger set covers the legal subset. A failure in the larger set needs a real companion word and native replay before it counts as a physical failure.

With flexible prefix timing, A35 succeeded at all 55,659 post-mark boundaries in that larger set. The boundary count measures reachability, not independent trials or a population accuracy estimate. A21 and A24 tied on every native score in this scope. Resampling those scores cannot distinguish that pair.

These conclusions apply to the frozen controllers, protocol and 17 source pairs. A35 remained an unelected research candidate. The public engine and installed controller were unchanged.

## Reproduction record

- [A31](../demo_data/first_response/A31.json) and [A35](../demo_data/first_response/A35.json) are the original graph rows from #3782, generated in #3781 pool 3. Each row has 11 input weights, 8 previous-state weights and a threshold. A bit fires when the weighted sum strictly exceeds the threshold.
- [Trace data](../demo_data/first_response/traces.json) contains the eight introduction controls, the leading-blank witness and the contiguous witness. Tick numbers count clocks. Mark indices count data samples. A blank advances the controller without consuming a sample.
- Receipt #3782 archive SHA-256 is `adead76cccfe7725e5ede6c04d5d51ded1ecf9492c36e140c9cd40237cd36cbc`. The included files are extracts. Their own SHA-256 values are pinned in the replay.

See the [research journal](../JOURNAL_SUMMARY.md) and [standing rules](../README.md#the-12-standing-rules-of-r01).
