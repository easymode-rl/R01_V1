# R01 v1.1 · #0652 source release

R01 builds and reuses small circuits on a regular home PC. Each cell adds its connected inputs, checks a threshold, and outputs a bit. Feeding some of those bits back gives the circuit memory. Once R01 learns a circuit, it can save the weights and use that circuit in another task.

For example, R01 evolved one 4-bit slice that can hold, increment, decrement, or shift a register. We connected eight copies of that slice into a 32-bit core with zero retraining. Z3 checks the assembled circuit against the instruction rules.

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

## Run the demos

Use Python 3.10 or newer. From the repository folder, install Z3 once.

```powershell
python -m pip install z3-solver
```

| Command | What it shows |
|---|---|
| `python -B run_demo.py alu` | Reuses the saved 4-bit slice in a 32-bit core, checks 55 ticks, and shows how cutting a ripple link breaks the proof. |
| `python -B run_demo.py switchboard` | Replays 256 four-stage missions, checks the protected shelf hashes and original trace, and freezes each router level in turn. |
| `python -B run_demo.py memory` | Replays the Delayed-Cue Shield and Key-and-Door policies learned from episode scores alone. Cutting feedback drops each from 256/256 to 0/256. |
| `python -B run_demo.py ladder` | Reuses AND and a serial adder to check all 65,536 byte products, a 13-cell MAC, and a 38-cell recurrent threshold guard. |

Run all four with `python -B run_demo.py all`. The demos use saved weights and run fresh checks with no compiler or GPU. `UNSAT` means Z3 found no failure under the proof's stated conditions. `SAT` on an ablation confirms a failure is possible.

## Explore the source

- [demos/](demos/) contains the reference executor, replay, and proof code. [demo_data/](demo_data/) contains weights, sealed scenarios, and provenance.
- [bank/](bank/) holds five verified components. [target/](target/) contains the search code, [core/](core/) the runtime dependencies, and [roles/](roles/) the role designs.
- [JOURNAL_SUMMARY.md](JOURNAL_SUMMARY.md) summarizes the verified experiments and where search got stuck.

The #0652 launcher exposes both new modes. On Windows you can verify the bundled board with the same Python-only backend as Demo 2.

```powershell
& ".\Train Challenger.cmd" --target examples\switchboard.json --skill-switchboard
```

For new synthesis, use 64-bit Python 3.12, Z3, and LLVM-MinGW on Windows. Build a separate native working copy. In that copy, `--outcome-learn` evolves a fresh Shield from episode scores and `--skill-switchboard` can run the native board or train an incremental shelf addition.

```powershell
python -B build_native.py ..\r01-native
Set-Location ..\r01-native
& ".\Train Challenger.cmd" --target examples\outcome-shield.json --outcome-learn
& ".\Train Challenger.cmd" --target examples\switchboard.json --skill-switchboard
```

R01 is experimental. It was built on a home PC and is released as is under the [MIT License](LICENSE). Copyright © 2026 Easymode.RL.

[Recurrent Binary Discord](https://discord.gg/mHpv5wtRp)
