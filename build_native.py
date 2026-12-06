"""Build the Windows native search engine in a separate, new working copy."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
SLOT = "core/R01/research/paid-action-margin/native-slot/"
TARGETS = {
    "native/starter.c": "core/R01/work/application-bridge293/recurrent-agent-transfer-5.exe",
    "core/RBC IDE/runtime/engine/runtime/rbc_sparse_executor.c":
        "core/RBC IDE/windows/native/rbc_sparse_executor.dll",
    SLOT + "binder-msg0252/transport.c": SLOT + "binder-msg0252/transport.dll",
    SLOT + "binder-msg0259/keypool259.c": SLOT + "binder-msg0259/keypool259.dll",
    SLOT + "role12_0662.c": SLOT + "role12_0662.dll",
    SLOT + "cegis-msg0292/fresh.c": SLOT + "cegis-msg0292/bridge.dll",
    SLOT + "cegis-msg0296/composed.c": SLOT + "cegis-msg0296/bridge.dll",
    "native/program.c": "target/bridge/compose/program.dll",
    "native/graph.c": "target/bridge/online/lib/graph.dll",
    "native/vm.c": "target/bridge/online/lib/vm.dll",
    "target/engine/cascade/engine.c": "target/engine/cascade/engine.dll",
    "target/bridge/lifelong/board.c": "target/bridge/lifelong/board.dll",
    "target/bridge/lifelong/skill.c": "target/bridge/lifelong/skill.dll",
    "target/bridge/bank-compose/bank_native.c": "target/bridge/bank-compose/bank_native.dll",
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory outside the source tree")
    parser.add_argument("--cc", default="x86_64-w64-mingw32-clang", help="64-bit MinGW-w64 GCC or clang")
    args = parser.parse_args()
    destination = args.destination.resolve()
    if destination.is_relative_to(ROOT) or destination.exists():
        parser.error("Choose a new destination outside the source tree.")
    compiler = shutil.which(args.cc)
    if not compiler:
        parser.error("Install a 64-bit MinGW-w64 compiler or use the Python demo.")
    triple = subprocess.check_output([compiler, "-dumpmachine"], text=True).strip().lower()
    if not triple.startswith("x86_64") or not any(tag in triple for tag in ("mingw", "windows-gnu")):
        parser.error("The compiler must target 64-bit Windows GNU.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        build = Path(scratch) / "release"
        shutil.copytree(ROOT, build, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        for source, output in TARGETS.items():
            target = build / output
            target.parent.mkdir(parents=True, exist_ok=True)
            options = ["-shared", "-Wl,--export-all-symbols"] if target.suffix == ".dll" else []
            flags = ["-O2"]
            if source.startswith("target/bridge/lifelong/"):
                flags = ["-O3", "-DPACK_PORTS"]
            elif source in (SLOT + "role12_0662.c", SLOT + "cegis-msg0292/fresh.c",
                            SLOT + "cegis-msg0296/composed.c"):
                flags = ["-O3"]
            subprocess.run([compiler, *flags, "-s", *options, str(build / source), "-o", str(target)], check=True)
        build.rename(destination)
    print(f"Built {len(TARGETS)} native modules in {destination}")

if __name__ == "__main__":
    main()
