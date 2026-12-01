"""Task 127b launcher (T183) around the frozen runner (run127.py is not changed).

1. Lazy B1-NL drafts for B3-NL (AM126-3): run127 reads the recorded B1-NL answers once at start. In `main_pypi`, B1-NL runs in
   the same process before B3-NL, so the answers must be re-read when a draft is missing. This wrapper supplies a mapping
   that reloads the outcomes file on a miss.
2. Optional work-order reduction for 127b (§3.2): `--b3-p1p2-only` limits Cargo B3-NL to the P1 and P2 populations.
Usage: python -m ...stage127.run127b [--b3-p1p2-only] --plan main_pypi --out main_pypi
"""
import argparse
import sys

from . import run127
from .common127 import TASK, read_jsonl, utc
from .populations127 import membership


class LazyB1(dict):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.reload()

    def reload(self):
        if self.path.exists():
            for o in read_jsonl(self.path):
                if o["condition"] == "B1-NL":
                    self[(o["model"], o["nl_id"])] = o["output"]["shown"]

    def get(self, key, default=None):
        if key not in self:
            self.reload()
        return super().get(key, default)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--b3-p1p2-only", action="store_true")
    args, rest = parser.parse_known_args()
    out = rest[rest.index("--out") + 1]
    plan = rest[rest.index("--plan") + 1]
    src = TASK / ("main_cargo" if plan == "main_cargo_b3" else out) / "outcomes.jsonl"
    run127.recorded_b1 = lambda plan_, run_dir: LazyB1(src)
    if args.b3_p1p2_only:
        original = run127.plan_jobs

        def reduced(p):
            jobs, bases = original(p)
            if p == "main_cargo_b3":
                jobs["B3-NL"] = [i for i in jobs["B3-NL"] if membership(i) in ("P1", "P2")]
            return jobs, bases
        run127.plan_jobs = reduced
        (TASK / out).mkdir(parents=True, exist_ok=True)
        run127.log(TASK / out, f"BUDGET REDUCTION (work order §3.2, 127b) at {utc()}: Cargo B3-NL limited to P1 and P2")
    sys.argv = [sys.argv[0]] + rest
    run127.main()


if __name__ == "__main__":
    main()
