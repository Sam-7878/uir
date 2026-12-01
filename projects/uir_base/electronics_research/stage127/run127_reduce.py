"""Work order §3.2 budget reductions for a resumed run, applied without changing the frozen runner (run127.py).

Reductions, in the work order's order (B1-NL, UIR-NL-1 and B5-NL P2 are never reduced):
  --b5-p1 100     : B5-NL P1 subset 200 -> 100 (the 100 drawn with seed '127:b5p1-100' from the frozen 200)
  --b2-skip-hard  : B2-NL without the hard strata (ambiguous_no_metric, unanswerable_field, multi_metric)
The runner is resumable, so items already recorded (all models before the restart) are unaffected; the reduced lists only
shorten what is still to run. Each use is logged in RUN_LOG.md and reported (deviation from the planned run size, not an
amendment of endpoints or rules).
"""
import argparse
import random
import sys

from . import run127
from .common127 import utc
from .populations127 import membership

HARD = ("ambiguous_no_metric", "unanswerable_field", "multi_metric")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--b5-p1", type=int, choices=(100, 200), default=200)
    parser.add_argument("--b2-skip-hard", action="store_true")
    args, rest = parser.parse_known_args()
    original = run127.plan_jobs

    def reduced(plan):
        jobs, bases = original(plan)
        notes = []
        if args.b5_p1 == 100 and "B5-NL" in jobs:
            p1 = sorted((i for i in jobs["B5-NL"] if membership(i) == "P1"), key=lambda i: i["nl_id"])
            keep = {i["nl_id"] for i in random.Random("127:b5p1-100").sample(p1, 100)} if len(p1) > 100 else {i["nl_id"] for i in p1}
            jobs["B5-NL"] = [i for i in jobs["B5-NL"] if membership(i) != "P1" or i["nl_id"] in keep]
            notes.append(f"B5-NL P1 subset {len(p1)} -> {len(keep)} (seed 127:b5p1-100)")
        if args.b2_skip_hard and "B2-NL" in jobs:
            before = len(jobs["B2-NL"])
            jobs["B2-NL"] = [i for i in jobs["B2-NL"] if i["stratum"] not in HARD]
            notes.append(f"B2-NL hard strata removed {before} -> {len(jobs['B2-NL'])}")
        return jobs, bases

    run127.plan_jobs = reduced
    sys.argv = [sys.argv[0]] + rest
    run_dir = None
    for i, a in enumerate(rest):
        if a == "--out":
            run_dir = run127.TASK / rest[i + 1]
    if run_dir is not None:
        run_dir.mkdir(parents=True, exist_ok=True)
        run127.log(run_dir, f"BUDGET REDUCTION (work order §3.2) at {utc()}: b5_p1={args.b5_p1} b2_skip_hard={args.b2_skip_hard}")
    run127.main()


if __name__ == "__main__":
    main()
