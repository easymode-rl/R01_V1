# What worked on the home PC

| Experiment | Verified result | What the result buys a builder |
|---|---|---|
| Live engine, #0637 | The installed system had 22 roles. Eight launcher controls ran through the live caller. Scalar search reproduced the earlier circuit, proof, and decision trace. | A working baseline for checking that a new search method preserves an existing behavior. |
| Shared-layer DAGs, #0582 | One shared layer fed four outputs. Six of 12 whole controllers and 27 of 48 channels proved exact. Native cycles per tick fell 43.67% on the shared proved controllers. The 92.38% episode result fell short of the 92.55% survival gate. | Sharing a useful hidden computation can reduce execution cost. A mistake in a shared component can affect several outputs. |
| Overlapping residual cascades, #0596 | One-cell clauses reading all eight inputs gave 9/16 exact channels. Traffic passed all four channels and its full safety and service contract. | A later clause can correct a mistake while preserving a useful earlier circuit. |
| Online learning and closure, #0623 | The stream started with zero examples and used no in-stream Z3. Post-stream counterexample patches reached 16/16 plant-reachable channels, 4/4 contracts, and 1,024/1,024 drift-free episodes in 114.66 CPU seconds. Two channels also proved exact on unrestricted histories. | Verify the domain the controller will actually encounter and retain the incumbent when a small repair suffices. |
| Hidden state, #0631 and #0632 | Per-bit training used teacher state on observed transitions. After closing the internal register, all four machines in each panel proved exact on both the task output and the full state word. The second panel included a 4-bit accumulator. | Intermediate supervision can make synthesis tractable while leaving state pins internal at runtime. |
| Reusable ALU slice, #0635 | One evolved four-instruction 4-bit slice and one evolved opcode gate composed into 8-, 16- and 32-bit registers with zero retraining. Whole-system flag and register proofs passed at all widths. Cutting the first ripple link produced counterexamples. | A supplied interface and topology let one learned component serve many widths. Z3 checked the 32-bit state space symbolically. |
| Automatic component selection, #0639 | Native Role 12 screened three verified memory components one at a time. All three controllers selected the relevant component. All six outputs proved exact, all 768 standard and 192 stress programs survived, and removing the elected component broke both outputs on every task. | A small bank of previously verified skills can support blind retrieval under a new output policy. |

## Dead Ends to Avoid

- A single polarity for a whole stateful trajectory hid valid leaves whenever sibling activity changed the output sign. Score informative ticks separately.
- Disjoint two-input trees could not represent most channels in the four unfactored controller tasks. Check representability before increasing the search budget.
- A full episodic buffer that always kept the first observations stopped learning from late mistakes. Track admissions and test on fresh episodes.
- Rebuilding an entire cascade for one counterexample wasted CPU. Try a residual patch first and retain a rebuild fallback.
- Grading only the last tick of a trajectory concealed intermediate counter errors. Inspect full traces and verify from reset.

