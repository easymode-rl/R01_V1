# Which report should R01 trust?

Lesson 240 · December 17, 2026 · Research receipt #3986

Two channels report the same event. One is reliable for a while. The other sometimes flips the answer. R01 must commit to a channel before seeing the two current bits. A check arrives one tick later, when it can help with the next decision.

The learned rule is simple to state. Remember which channel was right the last time the channels disagreed and their answer was checked. Keep that preference when they agree. Use the saved starting preference until the first informative check.

| Tick | Reports now | Check of the previous pair | Channel chosen | Why |
|---|---|---|---|---|
| 1 | 0, 1 | No earlier evidence | Left | Example starting preference |
| 2 | 0, 0 | 1 | Right | Right was correct on tick 1 |
| 3 | 1, 1 | 0 | Right | Both were correct on tick 2 |
| 4 | 0, 1 | 1 | Right | Both were correct on tick 3 |

This illustrative sequence starts at the first real reports. At tick 4 the controller can still be wrong if the reliable source has just changed.

## Replay the choices

From the repository root with Python 3.12, run

```console
python -B -m demos.reporter
```

The [standalone verifier](../demos/reporter.py) uses the standard library. It reads [frozen component transitions, elected connections, trace hashes and test counts](../demo_data/reporter.json). It checks **36 cases, 2,304 reachable transitions and 5,472 native address bytes**. The optional common launcher also supports `python -B run_demo.py reporter` after [setup](../README.md#run-the-demos).

1. The low two bits of each input word contain the current reports. Bit 2 is the check of the preceding pair. Two delay registers start at zero. Only delayed reports and the check enter the decision.
2. Each saved layout selects two records, a command path and an output orientation. The first two indices address triples ordered by record number, first pin and second pin, each from 0 through 2. The pins carry previous left, previous right and the check. Each transition table entry packs the next state in the high bits and the emitted bit in the low bit.
3. The verifier visits every reachable combination of circuit state and specification state. For each it tests all eight input words. A mismatch reports a shortest failing history. Revisiting a state adds no new future behavior, so this traversal covers arbitrarily long input sequences.
4. For every edge, it replays the entire path from reset in breadth-first order. It compares the SHA-256 digest of the resulting address bytes with the recorded native digest for that case. The independent rule checks the address even if the two reports happen to agree.

This is a portable replay of the reporter layer. The original research used native recurrent components and the unchanged Role #21 traversal and Role #12 elections. The replay loads the elected records directly. The accuracy table uses aggregate counts from the original tests. Reproducing training, the downstream forecast system and the complete blind test would require additional research assets.

## What changed during practice?

The researcher supplied 4,374 possible connections per case. Each candidate received an aggregate score for the reports it actually selected when those reports were later checked. No target channel address was provided. Each arm used 910 graded events over 1,024 ticks, with 36 physical cases drawn from nine course designs. The two arms together produced 314,928 native ballots.

In 32 short episodes, a disagreement was followed by three agreements. In one arm the final scored pair agreed, so either choice earned the same score. In the other the unreliable reporter's bit changed, exposing the choice. Both arms elected the **same 36 layouts**. The score gap between the best exact and best incorrect choices grew in 28 cases, but no winner changed. These data give no evidence that the extra contrast improved blind accuracy.

## What the proof leaves open

The proof checks whether the selector consistently follows the evidence it receives. The accuracy measurements compare it with the real outcome. The later forecast uses the selected report in a separate memory controller.

| Blind condition | Selected report correct | Correct on disagreements | Final forecast correct |
|---|---:|---:|---:|
| Reliable identity changes every 128 returns | 99.267% | 98.528% | 97.571% |
| Reliable identity changes every 16–48 returns | 96.911% | 93.799% | 96.749% |
| Independent random identity each return | 75.406% | 49.899% | 90.362% |
| Corrupted checks | 86.178% | 71.843% | 93.163% |

The blind panel comprised 24 independent tapes across arithmetic, register status and register history comparisons. Each main condition had 1,769,472 replayed ticks per arm including repeated controller configurations. The shorter controls had 442,368 ticks each. Treat the tape as the independent unit.

The random-identity row shows why disagreement accuracy matters. A channel can be correct three quarters of the time by always reporting truth half the time and guessing the other half. When the channels disagreed and the reliable identity was freshly randomized, the selector had no evidence about which one was right.

Under a fixed reliable identity, first-disagreement accuracy was 49.074%. After the check arrived, the next three disagreements were correct on 5,184 of 5,184 decisions at each tested gap of 7, 16 and 31 ticks per arm. That result depends on the identity staying stable and the check being truthful.

See the [research log](lessons-200-240.md), [standing rules](../README.md#the-12-standing-rules-of-r01) and [separate starter hardware record](../STARTER_HARDWARE.md).
