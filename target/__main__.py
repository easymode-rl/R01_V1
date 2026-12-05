"""Opt-in bank composition while preserving the deployed entry point."""
import runpy
import sys

if __name__=="__main__":
    if "--bank-compose" in sys.argv[1:]:
        from bank_dispatch import main
        main()
    else:
        runpy.run_module("dispatch652",run_name="__main__")
