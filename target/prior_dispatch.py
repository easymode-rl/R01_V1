"""Strip the opt-in worker count before delegating the exact promoted CLI."""
import argparse
import runpy
import sys
import time

def main():
    entry=time.perf_counter(),time.process_time()
    argv=sys.argv[1:]
    if any(v.partition('=')[0]=='--workers' for v in argv):
        parser=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
        parser.add_argument('--workers',type=int,action='append')
        args,argv=parser.parse_known_args(argv)
        if len(args.workers)!=1 or args.workers[0]<1:
            parser.error('Supply one positive --workers count.')
        if args.workers[0]>1:
            if '--help' in argv or '-h' in argv:
                print('--workers N    Parallel #0292 restarts; default 1. N > 1 uses wall-clock primary seconds.')
            from parallel_goal import goal_directed_main
            return goal_directed_main(argv,args.workers[0],entry)
        sys.argv[1:]=argv
    runpy.run_module('promoted_dispatch',run_name='__main__')

if __name__=='__main__':raise SystemExit(main())
