# Research highlights

## December 16–17, 2026 · Which earlier result should change the next decision?

In [Lessons 200–240](research/lessons-200-240.md), R01 reused arithmetic and register programs, learned how to match late results with earlier forecasts and learned when an older answer still carries useful information. Lesson 236 is a controlled example of a teaching change that helped. Making a hidden decision visible in the final arithmetic bit raised the number of exact controllers from 29/36 to 36/36.

The same idea produced **no additional wins** in Lesson 240. Both training conditions elected the same 36 reporter selectors. Each passed the full finite-state check. When the trustworthy reporter changed unpredictably, accuracy on disagreements was 49.899%. The [reporter study and replay](research/reporter.md) explain how both findings can be true.

An earlier [first-response experiment](research/first-response.md) shows how one blank tick exposed a controller that asked twice despite a perfect practice score.

## Starter hardware · Hardened v3

**RESEARCHER-ENGINEERED STARTER HARDWARE (constructed and Z3-verified by GPT-6.3, NOT self-discovered by R01)**

The [hardware provenance record](STARTER_HARDWARE.md) documents this separate addition to the Windows installation. It is excluded from learned skill counts.

## How much does a larger library help?

The #3749 installation contained 2,692 skills. A cold audit in #3750 matched 2,692 distinct canonical behaviors and reproduced 5,456 all-history proofs, 1,543,340 sealed runs and 13,444 causal cuts. Those checks establish that the saved circuits meet their specified contracts. Choosing the right circuits on new questions is a separate test.

| Exact answers | Earlier library (2,426) | Updated library (2,692) | Updated primitives alone (996) |
|---|---:|---:|---:|
| #3751 · Original math and coding exam | 13/34 | 13/34 | 13/34 |
| #3752 · Fresh held-out exam | 12/27 | 22/27 | 22/27 |

The smaller control reproduced all ten gains on the fresh exam. For the combination questions, the test harness supplied the component requests and their output order. These scores leave open whether R01 could independently break down the same problems.

## December 2026 · Memory, mistakes and selection

The 19 studies from #3764 through #3782 used isolated copies. Each row describes its own experiment. Scores across rows use different controllers and tests. The [first-response study](research/first-response.md) includes a runnable replay and explains how a controller can pass every election case and still fail a legal input.

| Research receipts | What changed the next experiment |
|---|---|
| #3764–#3767 · Distraction | In #3764, B4 scored 4,072/4,096 on time versus B3's 3,064. Changing the type of distraction exposed a new weakness. By #3767, V preserved the right answer at both tested openings on 9,120/9,216 cases versus 6,912 for I1. |
| #3768–#3770 · Updating memory | U followed a second, conflicting mark at both openings on 4,096/4,096 cases. Short gaps and equal replies still caused errors. J later passed 4,072/4,096 combined blocks, yet only 39/64 starting contexts passed every legal continuation. |
| #3771–#3773 · Practice and selection | The common test tied six finalists with the starter at 2,720/2,720. The next study tested the frozen finalists separately. Some recovered earlier cases only by requesting a different input. Requiring two difficult alternatives produced no advantage for the elected controller. |
| #3774–#3776 · Timing | Adjacent practice improved the elected controller from 117 to 126 of 144 certified contexts. The three individual seed changes were +6, +9 and −24. A later controller passed 152/152 first-tick confirmation sets. Both practice methods elected the same graph. |
| #3777–#3779 · Loss of information | Only one source supplied matched failures, so the planned cross-source training comparison stopped. A frozen audit found both recoverable errors and histories that reached exactly the same decision state while requiring opposite answers. |
| #3780–#3782 · Election coverage | One unelected finalist closed all 360 development contexts on both probe options. The selected controller lost 52 previously correct contexts. A later test exposed failures during the interval between requesting a probe and receiving its first informative reply. |

## Earlier results

| Receipt | What worked |
|---|---|
| #0637 | The 22-role engine passed eight live launcher checks, including the scalar circuit, proof, and trace replay. |
| #0582, #0596 | Shared-layer DAGs proved 6 of 12 whole controllers. Overlapping residual cascades proved 9 of 16 channels, including all four Traffic channels and its safety and service contract. |
| #0623 | Online training started with zero examples. Incremental post-stream repairs reached 16/16 plant-reachable channels, 4/4 contracts, and 1,024/1,024 sealed episodes in 114.66 CPU seconds. |
| #0631–#0632 | Training one next-state bit at a time and closing the recurrent loop yielded exact hidden-state circuits, including a 4-bit accumulator. |
| #0635 | One saved 4-bit slice built 8-, 16-, and 32-bit cores without retraining. Whole-system proofs passed. Cutting the first ripple link broke them. |
| #0639 | Screening saved components one at a time selected the right one on three tasks and proved all six outputs. |
| #0641–#0642 | A saved AND and serial adder built the byte multiplier. Reusing the multiplier and adder built a 13-cell MAC. A newly evolved latch and policy made a 38-cell guard that retained its alert after the accumulator wrapped. |
| #0643–#0644 | Policies trained purely on episode outcomes learned to time a shield, collect a key and open a door, and make repeat deliveries. Cutting feedback broke the shield and door policies on every sealed episode. |
| #0645, #0647, #0649 | The libraries grew from 5 to 15 to 64 skills. The final switchboard used just the three skills it needed, cleared 256/256 gauntlets, and saved 98.46% of native cycles against its matched always-on control. |
| #0650 | Learned a fourth skill from episode scores and installed it on Shelf 7. All 56 protected skills and seven shelf routers kept their hashes. The new board proved exact, cleared 256/256 four-stage missions, and reproduced every tick of the original three-stage tests. |
| #0651–#0652 | Promoted opt-in `--outcome-learn` and `--skill-switchboard` after the copy and rollback checks. The live Shield passed 256/256 and dropped to 0/256 with feedback cut. The live four-stage board saved 98.51% of native cycles and called none of its 60 distractors. |
| #0655–#0656 | Native elections discovered the right bank components and their external pin wiring. The two-component arm proved all six outputs, completed 960 sealed episodes, and passed independent component cuts and JSON reload. |
| #0657 | Same-tick wiring from the first component into the second solved both serial controllers. The control stayed parallel. Cutting the serial edge broke only the counter output. |
| #0658–#0659 | Promoted opt-in `--bank-compose` after copy, rollback, and live checks. Both saved v3 graphs proved exact and reproduced all 49,152 live sealed ticks on reload. Demo 5 reruns these proofs and the serial cut in Python. |
| #0660 | The 29-cell Vulcan cascade checked all 256 flag combinations and caught 1,000/1,000 simulated extraction errors. Z3 proved that invalid forms cannot pass under the specified flags. Demo 7 replays the certified cascade. |
| #0664 | The 83-cell Role #12 replaced 485 cells with equivalent results. Live CPU cycles fell 40.7% for the full chooser and 77.3% for numeric votes. |
| #0668 | The 50-cell Role #21 cursor reduced six ticks to two. Live caller cycles fell 51.5%, and fixed-work Regulator CPU fell 20.7% while matching every slot ballot. |
| #0669–#0671 | Saved components built a 10-cell divider, 9-cell square root, 13-cell circle test, and 15-cell signed PID controller. Divider and square root each matched all 65,536 cases. Z3 proved the circle result across all 16,777,216 triples. The PID reached the one-unit lock band on 256/256 simulated episodes versus 0/256 for P-only control. Demo 6 reloads all four skills. |

## The 12 Standing Rules of R01

The [standing rules](README.md#the-12-standing-rules-of-r01) set the standard for design, replay, verification, and promotion. Rule 10 keeps general analysis and control in the 22-role core and stores task-specific skills, memories, and thoughts in a separate on-demand library. Rule 11 focuses the work on the learner, computing and the coding agent. Rule 12 requires independent consistency and capacity checks before extended training. Any examiner solution stays outside the learner. The #0659 target takes generic requests and loads verified components from the bank.

## Dead Ends to Avoid

- Grading only the final tick concealed intermediate errors. Check complete traces.
- Keeping only the earliest observations prevented late mistakes from influencing learning. Track what memory admits and evicts.
- Rebuilding a whole cascade for each counterexample wasted CPU. Try a small repair first.
- Choosing a skill on every tick allowed transient readings to switch a correct policy out mid-stage. Route on the stage transition.
- Training both router levels at once let untrained shelves make good routes look bad. Train shelves first, freeze them, then train the top router.
