# R01 · Recurrent binary circuits on a home PC

R01 builds and reuses small circuits on a regular home PC. Each cell adds its connected inputs, checks a threshold, and outputs a bit. Feeding some of those bits back gives the circuit memory. Once R01 learns a circuit, it can save the weights and use that circuit in another task.

**Research update · December 17, 2026** — Which of two reports should R01 trust when it can only check yesterday's answer? In Lesson 240, all 36 learned selectors followed the specified rule across every modeled input history. With a stable source, the first disagreement was essentially a guess. After one informative check they got all 5,184 subsequent decisions right at each tested gap. [Read the experiment and its limits](research/reporter.md).

Run `python -B -m demos.reporter` from this folder with Python 3.12. This standalone replay uses the standard library. It checks the frozen selectors against native trace hashes and shows what happens when the checks themselves are wrong.

The [research log for Lessons 200–240](research/lessons-200-240.md) covers arithmetic composition, retrieval costs, delayed outcomes and memory. This update adds research evidence and a demo to the public v1.8 engine. The isolated experiments remain separate from the live installation.

The [research journal](JOURNAL_SUMMARY.md) covers the separate 2,692-skill installation, the smaller library that tied it on two exams, and the memory experiments that followed. The repository includes selected reproducible examples.

For example, R01 evolved one 4-bit slice that can hold, increment, decrement, or shift a register. We connected eight copies of that slice into a 32-bit core with zero retraining. Z3 checks the assembled circuit against the instruction rules.

R01 can also choose saved components and wire their ports. It learned to send a pattern detector’s output into a decade counter and chose parallel wiring for a separate code gate. The same reuse approach built integer division, square root, circle collision, and a discrete PID controller. The saved circuits are readable JSON.

## Starter hardware · Hardened v3

**RESEARCHER-ENGINEERED STARTER HARDWARE (constructed and Z3-verified by GPT-6.3, NOT self-discovered by R01)**

The [hardware provenance record](STARTER_HARDWARE.md) documents this separate addition to the Windows installation. It is excluded from learned skill counts.

## Core improvements

| Role | Deployed change | Measured native savings |
|---|---|---|
| #12, component choice | 485 to 83 cells | 40.7% fewer cycles through the full chooser and 77.3% fewer through the numeric vote |
| #21, closure scan cursor | 74 to 50 cells and 6 to 2 ticks per advance | 51.5% fewer cycles per advance through the caller and 20.7% less CPU on fixed-work Regulator search |

Both replacements passed Z3 equivalence and reproduced the recorded elections. These numbers come from the matched live native runs. The Python demos verify saved circuits and trace results.

### Promoted live engine speedups

Across the promoted changes in #0683–#0703, fixed-work Regulator CPU time went from 24.453 s to 2.133 s (**11.5× faster**). The fixed-evaluation slice of six unseen tasks went from 44.719 s to 1.234 s (**36.2× faster**) by the generated-kernel promotion in #0700. These are CPU-time comparisons on the archived workloads. The six-task timing covers a slice of the full panel.

### Promoted live synthesis capabilities

- **#0715** added `--coupled-cascade`. The promoted engine proved four of six frozen unseen tasks and eight of twelve output channels.
- **#0719** added hierarchical search across a 64-skill bank. The live launcher reproduced the verified two-skill serial, two-skill parallel, and three-skill serial circuits.
- **#0722** added `--register-skill` to the live hierarchical caller. It publishes an immutable skill after an all-history UNSAT proof and tries a wider beam when the fast candidate fails to close.

The public source launcher exposes the original bank-composition path described below. Demo 12 replays the frozen hierarchical and compounded circuits with Python and Z3.

### Isolated experiments

- **#0680** evolved new four-bit adder and subtractor slices and reused the borrow signal for comparisons. The 16-program switchboard used **52.92% fewer native cycles** than its matched bit-serial control.
- **#0704 and #0706** trained small circuits to drive external binary stacks. These controllers are available as saved skills in Demo 9.
- **#0707–#0710** progressed from postfix arithmetic to an interpreter with a data stack, a control stack, a program counter, and indexed RAM. Demo 10 replays the frozen #0710 controller and arithmetic organs.
- **#0711–#0712** evolved an infix compiler and a structured statement and loop compiler. Demo 11 runs both compilers with the unchanged #0710 CPU and frozen arithmetic.

## What runs each tick?

The switchboard keeps its skill library on disk. It runs the routers when a stage starts and executes one selected skill per tick. Growing the library from 5 to 64 skills increased the number of stored cells while the measured number of active cells stayed small.

| Archived experiment | Skills / stored skill cells | Active cells/tick | Native cycles/tick | Cycle savings vs its always-on control |
|---|---:|---:|---:|---:|
| #0645 · 5-skill router | 5 / 24 | 8.73 | 290.5 | 66.43% |
| #0647 · 15-skill event-driven router | 15 / 74 | 4.61 | 160.5 | 93.14% |
| #0649 · 64-skill two-level switchboard | 64 / 322 | 4.84 | 179.0 | 98.46% |
| #0652 · 64-skill lifelong switchboard | 64 / 322 | 4.70 | 177.2 | 98.51% |
| #0652 · Matched 64-skill always-on control | 64 / 322 | 322.43 | 11,862.1 | — |

The lifelong board added a learned reactor and cleared 256/256 four-stage missions with zero calls to 60 distractors. Z3 checked every stage order and legal disturbance history. All 56 protected skills and seven shelf routers kept their SHA-256 hashes, and all 20,223 original mission ticks matched. The cycle savings come from the matched native run. The compiler-free demo checks the same traces and counts active cells on your machine. The 5-skill benchmark used a different mission and explicit context inputs.

## Program Conductors

The Conductors in #0672–#0674 learned four-tick algebra, branches driven by live register flags, and variable-length loops that signal when to stop. Training used terminal outcomes. #0675–#0677 added two-register algorithms, chained phases, and three tasks for which Z3 ruled out even an arbitrary one-bit controller. The winning circuits on those three tasks used two feedback bits.

#0678 expanded a four-cell Program Router from eight frozen Conductors to ten. #0679 filled all 16 slots while preserving the ten previous conductors and three math organs byte-for-byte. The expanded board matched all 879,132 valid native queries with no calls to an unselected Conductor. On a matched 16,384-query panel, on-demand dispatch saved 91.47% of native routing and Conductor cycles and 16.01% end-to-end versus ticking all 16. Both arms ran the same arithmetic and sensors.

Demo 8 independently replays the frozen graphs in Python and compares complete trace hashes against that native run. It reruns the component proofs, proves stable routing through blank clocks, and checks the Router and sample Conductor cuts. The cycle figures above are archived native measurements.

## External stack memory

One stack handles balanced parentheses, two kinds of nested brackets, and bit-stream reversal. Two stacks handle FIFO copy, exact duplicate recognition (`w#w`), and three-way counting (`aⁿbⁿcⁿ`). The circuits choose when to push and pop. The external stacks store the bits.

- **Native testing.** The frozen circuits matched all **26,440 held-out sequences** at lengths up to 64. The one-stack tasks and FIFO used lengths 10–64. Duplicate recognition and three-way counting trained through length 12, then tested at lengths 13–64.
- **Formal verification.** Z3 proved the modeled step and invariant rules for arbitrary stack depth. Demo 9 reruns those proofs, matches the full traces from the native tests, and reruns each stack-action cut after reloading the JSON.

## Stored-program stack CPU

The #0710 experiment evolved a 16-cell, 51-wire controller from short-program outcomes. Its outputs select stack actions, calls, returns, and jumps. The two stacks, program counter, and 32-word RAM carry execution state.

- **Native testing.** The archived CPU matched all 4,096 sealed programs, including 2,048 malformed programs. Valid cases included recursion up to 19 call frames, RAM Fibonacci through 32 iterations, pointer-indexed arrays of up to 16 elements, and programs combining subroutines, RAM, loops, and arithmetic.
- **Formal verification.** Z3 proved the step invariant for arbitrary modeled data- and control-stack depths with 32 words of RAM. The native tests use a finite execution watchdog. Demo 10 replays the complete sealed panel and matches its archived trace hashes, reruns the step and arithmetic proofs, checks six independent cuts, and repeats the replay after a fresh JSON load.

## Four-layer compiler-to-CPU stack

The 16-cell statement compiler handles assignments, nested do-while loops, and a final return. It delegates arithmetic to the frozen 14-cell infix compiler. The resulting bytecode runs on the frozen 16-cell CPU, which uses the saved arithmetic organs.

- **Native testing.** #0711 matched 4,096 sealed infix expressions with up to eight levels of parentheses. #0712 matched a separate 4,096 sealed structured programs with up to four nested loops and 32-word RAM. Each panel includes 2,048 malformed cases. The structured panel covers sum, power, factorial, RAM Fibonacci, and nested-loop combinations.
- **Formal verification.** Z3 proved the modeled step invariants at arbitrary operator-stack and block-stack depths. The downstream CPU proof models arbitrary data- and control-stack depths with 32-word RAM. Demo 11 matches archived bytecode, results, and trace hashes, reruns the cut proofs, and checks fresh JSON reload.

## Autonomous self-wiring and lifelong skill growth

In #0717, hierarchical search chose an 8-bit Detector, Mod-5, and Mod-6 from a 64-skill bank and wired them in series. In isolated experiment #0720, R01 saved a proved 1011 Detector → Mod-5 graph as Skill #65. It then reused that brick in Skill #66, `Skill #65 → Mod-16 → Mod-6`. The compounded graph has four underlying components and 7,680 reachable register states. Its wider beam closed the proof on the 65-skill bank. The 64-skill control remained inexact under the same search. #0722 later reproduced the automatic registration through the promoted live caller.

- **Native testing.** The three archived graphs each passed 256 standard and 64 stress runs, with zero distractors retained. Demo 12 replays them in Python and matches all 128,864 archived native ticks, including outputs and private states.
- **Formal verification.** Z3 checks reset and transition invariants and proves both outputs for every input history under the finite-state model. All 16 component and link cuts return SAT. Fresh JSON reload checks all 65 protected skill hashes and both registered transition tables.

## Run the demos

Use Python 3.12. From the repository folder, install the one demo dependency.

```powershell
python -m pip install -r requirements.txt
```

| Command | What it shows |
|---|---|
| `python -B run_demo.py alu` | Reuses the saved 4-bit slice in a 32-bit core, checks 55 ticks, and shows how cutting a ripple link breaks the proof. |
| `python -B run_demo.py switchboard` | Replays 256 four-stage missions, checks the protected shelf hashes and original trace, and freezes each router level in turn. |
| `python -B run_demo.py memory` | Replays the Delayed-Cue Shield and Key-and-Door policies learned from episode scores alone. Cutting feedback drops each from 256/256 to 0/256. |
| `python -B run_demo.py ladder` | Reuses AND and a serial adder to check all 65,536 byte products, a 13-cell MAC, and a 38-cell recurrent threshold guard. |
| `python -B run_demo.py wiring` | Checks the 160-state Packet-Batch Counter and a parallel code gate. Cuts the serial wire and shows the first wrong output. |
| `python -B run_demo.py math_suite` | Checks every byte division and 16-bit square root, sealed circle boundaries, and a simulated PID controller that locks in 256/256 episodes versus 0/256 for P-only control. |
| `python -B run_demo.py vulcan` | Checks all 256 combinations of eight form flags, catches 1,000 simulated extraction errors, and proves the approval rule. |
| `python -B run_demo.py program_switchboard` | Checks all 16 saved Conductors, 879,132 valid queries, stable Router hold, causal cuts, and fresh JSON reload. |
| `python -B run_demo.py stacks` | Replays six one- and two-stack skills, checks the archived native traces, and reruns arbitrary-depth proofs and stack-action cuts. |
| `python -B run_demo.py stack_cpu` | Replays all 4,096 sealed stored-program CPU cases, verifies the modeled step rules, and checks six causal cuts and JSON reload. |
| `python -B run_demo.py compiler_stack` | Replays both 4,096-case compiler panels through the frozen CPU and math organs. Checks archived traces, modeled proofs, causal cuts, and JSON reload. |
| `python -B run_demo.py skill_library` | Checks the 64-skill serial chain, registered Skills #65 and #66, archived traces, all-history proofs, and causal cuts. |
| `python -B run_demo.py first_response` | Replays two eight-cell controllers on ten menus and checks every state against the recorded native traces, including two failures. |
| `python -B run_demo.py reporter` | Checks 36 frozen reporter selectors over all reachable histories and recomputes accuracy from archived counts. |

Run all fourteen with `python -B run_demo.py all`. The demos use saved weights or transition tables and run fresh checks with no compiler or GPU. `UNSAT` means Z3 found no failure under the proof's stated conditions. `SAT` on an ablation confirms a failure is possible. Vulcan checks the eight supplied field flags against the demo's rules.

## Explore the source

- [demos/](demos/) contains the reference executor, replay, and proof code. [demo_data/](demo_data/) contains weights, sealed scenarios, and provenance.
- [bank/](bank/) holds five verified components. [target/](target/) contains the search code, [core/](core/) the runtime dependencies, and [roles/](roles/) the role designs.
- [The live source manifest](roles/live-source-manifest.json) records the promoted Role #12 and Role #21 artifacts and their hashes. The optional native build compiles the updated search bridges and numeric ballot and cursor paths.
- [JOURNAL_SUMMARY.md](JOURNAL_SUMMARY.md) summarizes the verified experiments and where search got stuck.

The Windows launcher supports `--bank-compose`, `--outcome-learn`, and `--skill-switchboard`. You can verify the bundled board with Python.

```powershell
& ".\Train Challenger.cmd" --target examples\switchboard.json --skill-switchboard
```

For new synthesis, use 64-bit Python 3.12, Z3, and LLVM-MinGW on Windows. Build a separate native working copy. In that copy, `--bank-compose` elects one or two compatible bank components and their pin wiring. `--outcome-learn` evolves a fresh Shield from episode scores. `--skill-switchboard` runs the native board or trains an incremental shelf addition.

```powershell
python -B build_native.py ..\r01-native
Set-Location ..\r01-native
& ".\Train Challenger.cmd" --target examples\bank-packet.json --bank-compose --audit-dir bank-audit
& ".\Train Challenger.cmd" --target examples\outcome-shield.json --outcome-learn
& ".\Train Challenger.cmd" --target examples\switchboard.json --skill-switchboard
```

The bank audit saves `circuit.json` in version 3 format. Each component carries a SHA-256 hash and an ordered list of input wires. A saved graph can be proved and replayed with the source launcher using a reload request with `action` set to `"reload"`, the same `machine`, a request-relative `circuit_path`, and input `programs`.

## The ultimate goal

The long-term goal is a machine that can learn through experience, develop its own understanding of relationships, remember successes and mistakes, recognize its limitations, develop strategies independently, create things its creator never explicitly taught it to create, and eventually participate in its own intellectual development.

The current research tests individual parts of that goal through math and coding tasks. Researchers design the lessons. R01's recurrent circuits make the choices credited to R01. Independent checks determine which claims the evidence supports.

## The 12 Standing Rules of R01

1. **Recurrent binary decisions.** Decisions credited to R01 come from its circuits. Host code runs, grades, verifies, and measures them.
2. **Design lessons, not circuits.** Set the task, exams, and feedback. R01 chooses the circuit.
3. **Auditable provenance.** Record edits, component origins, and lineage so another person can replay the result.
4. **Outcomes over aesthetics.** Judge designs by verified behavior and measured outcomes on the task.
5. **CPU is the cost that matters.** Measure active runtime cycles through the actual caller on equal work.
6. **Best-effort action.** Return the best available action by the deadline and label confidence and proof status.
7. **Copy-first safety.** Test on a copy, verify rollback, get explicit approval, and verify the live caller after promotion.
8. **Verifier gate.** State the claim and baseline up front. Check the gain independently in its claimed scope, and park unverified candidates.
9. **Bottleneck-driven priority.** Work on the largest measured gap in the system. Test competing explanations when the evidence is unclear.
10. **General Brain vs. Task-Specific Neural Network.** Keep the 22 roles and general control and routing circuitry for analysis, search guidance, and network control. Store task-specific skills, memories, and thoughts separately in the disk library and wake them on demand.

11. **Mission Scope (Core Brain & Recurrent Coding-Agent / IDE Focus Only)**

    R01 is a general-purpose recurrent binary learning engine and coding agent built to live inside a recurrent IDE. Every unprompted research step, automated loop, or benchmark must directly strengthen (a) R01's general learning, pattern-discovery, verification, or self-wiring/composition engine, (b) active CPU efficiency and scalability (Rule 5), or (c) core coding, computing, and IDE capabilities (compilers, interpreters, math/logic primitives, code/rule verification, and reusable skill libraries). Never launch unrelated specialty demos (such as drones, mowers, games, or physical-control toys) unless the user explicitly requests that specific specialty task.

12. **Feasibility Before Heavy Training (No Squeezing Impossible Boxes)**

    Before launching any multi-lesson or extended training campaign on a new or combined capability, first verify through independent read-only checks that:

    1. The combined requirements are mutually consistent (zero hidden contradictions), and
    2. A valid solution is mathematically feasible within R01's current architectural capacity (or establish a lower bound showing expansion is required).

    **Strict Firewall (Preserves Rule #2)**

    The examiner/researchers are allowed to verify THAT a solution exists, but MUST NEVER supply, copy, seed, or leak any examiner-found circuit or weights to R01. R01 must still discover its own solution strictly through lessons and experience. If the current architecture is proven insufficient, pause training and address the architectural capacity bottleneck before running more lessons.

Three protections apply throughout. Keep architecture limits scoped to the test, preserve reproducible evidence, and verify causal attribution with ablation or the relevant native control.

R01 is experimental. It was built on a home PC and is released as is under the [MIT License](LICENSE). Copyright © 2026 Easymode.RL.

[Recurrent Binary Discord](https://discord.gg/mHpv5wtRp)
