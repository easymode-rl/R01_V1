# Research highlights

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

## The 10 Standing Rules of R01

The [standing rules](README.md#the-10-standing-rules-of-r01) set the standard for design, replay, verification, and promotion. Rule 10 keeps general analysis and control in the 22-role core and stores task-specific skills, memories, and thoughts in a separate on-demand library. The #0659 target takes generic requests and loads verified components from the bank.

## Dead Ends to Avoid

- Grading only the final tick concealed intermediate errors. Check complete traces.
- Keeping only the earliest observations prevented late mistakes from influencing learning. Track what memory admits and evicts.
- Rebuilding a whole cascade for each counterexample wasted CPU. Try a small repair first.
- Choosing a skill on every tick allowed transient readings to switch a correct policy out mid-stage. Route on the stage transition.
- Training both router levels at once let untrained shelves make good routes look bad. Train shelves first, freeze them, then train the top router.
