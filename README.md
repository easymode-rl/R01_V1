# R01_Genome_Alpha

R01 builds and reuses small circuits on a regular home PC. Give it examples of what a circuit should do, and it searches for a network of binary threshold cells that fits them. Each cell outputs a 0 or 1. Feeding those bits back on the next tick gives the circuit memory.

For example, we gave R01 a 4-bit interface and a rule for connecting slices. R01 evolved a slice that can hold a value, add one, subtract one, or shift left. It also evolved the gate that feeds the first slice. We connected eight copies of the same slice to make a 32-bit core with no retraining. We used Z3 to check the register and output flag against the specification for every starting value and instruction.

## Run the demo

On 64-bit Windows with 64-bit Python 3.12, run these commands from this folder. The demo needs no compiler or GPU.

```powershell
python -m pip install z3-solver
python -B run_demo.py
```

The demo loads the saved circuits, assembles the 32-bit core, and runs 55 test ticks. Look for `55/55`. The proof prints `UNSAT` for the working core and `SAT` when the demo deliberately disconnects a carry wire. To try your own instruction sequence, edit [examples/alu32.json](examples/alu32.json) and run the demo again.

## Build a new circuit

To evolve a BCD counter that counts from 0 to 9 and wraps to 0, put 64-bit LLVM-MinGW on your path and run these commands.

```powershell
python -B build_native.py ..\r01-native
Set-Location ..\r01-native
& ".\Train Challenger.cmd" --target examples\bcd.json --per-bit-recurrent
```

The build creates a new sibling folder. With MinGW-w64 GCC, add `--cc x86_64-w64-mingw32-gcc` to the build command. Older two-input and tree search modes also use Node.js. A search can reach its time limit before finding a proven circuit.

## Explore the source

- `bank/` holds the five reusable circuits. `examples/` contains the demo programs and synthesis requests.
- `target/` contains the search code. `core/` contains its dependencies and the C runtime. `roles/` contains the 22 role designs.
- [Research highlights and dead ends](JOURNAL_SUMMARY.md) covers what worked and where the approach fell short.

R01 is experimental and released as is under the [MIT License](LICENSE).
