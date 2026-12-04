"""T228: template main run of AMENDMENT_125_TASK130 — Cargo main 600 cases x {qwen3-4b, ministral-14b, qwen3.8-27b} x {B1, UIR-T} + B-DET.

Wraps stage126/run126.run_template without changing its logic (AM126-1 schema-constrained calls, B-DET without a model, one resident
model, resumable). The only substitution: the Caller seed is the PREREG_125 seed 125 instead of run126's hard-coded 126 (recorded in
handoff/PRECHECK_130.md before any output). No scoring during the run.

  --plan dev   5 Task 125 pilot cases (harness check only; outputs are not scored)  -> dev_check/
  --plan main  600 Cargo main cases                                                 -> main_template/
"""
import argparse
import json
import threading
import time
from types import SimpleNamespace

from ..stage126 import run126
from ..stage126.common import Caller as Caller126
from .common130 import MODELS, TASK, TASK125, read_jsonl, utc, write_json

SEED = 125
CONDITIONS = ["B1", "UIR-T"]


def seeded(model, _seed, capture):
    return Caller126(model, SEED, capture)


def log(run_dir, text):
    with (run_dir / "RUN_LOG.md").open("a", encoding="utf-8") as f:
        f.write(f"- {utc()} {text}\n")


def progress(run_dir, stop, every):
    while not stop.wait(every):
        try:
            st = json.loads((run_dir / "STATUS.json").read_text())
            rows = read_jsonl(run_dir / "outcomes.jsonl")
            errs = sum(1 for o in rows if o.get("errors"))
            log(run_dir, f"progress: model {st.get('model')} case {st.get('case_index')}/{st.get('cases')}; rows {len(rows)}; rows with call errors {errs}")
        except Exception as e:  # noqa: BLE001
            log(run_dir, f"progress: status unavailable ({e})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", choices=("dev", "main"), required=True)
    ap.add_argument("--models", nargs="+", default=list(MODELS))
    ap.add_argument("--progress-min", type=float, default=55)
    a = ap.parse_args()
    if a.plan == "dev":
        rows = sorted(read_jsonl(TASK125 / "cases/cargo_pilot_runtime.jsonl"), key=lambda r: r["case_id"])[:5]
        run_dir = TASK / "dev_check"
    else:
        rows = read_jsonl(TASK125 / "cases/cargo_main_runtime.jsonl")
        run_dir = TASK / "main_template"
    run_dir.mkdir(parents=True, exist_ok=True)
    write_json(run_dir / "RUN_CONFIG_130.json", {"started_at_utc": utc(), "plan": a.plan, "cases": len(rows), "models": a.models,
                                                 "conditions": CONDITIONS + ["B-DET (no model)"], "seed": SEED,
                                                 "harness": "stage126/run126.run_template (AM126-1), seed substituted",
                                                 "amendment": "R128 prereg/AMENDMENT_125_TASK130.md", "scoring_during_run": False})
    log(run_dir, f"START plan={a.plan} cases={len(rows)} models={a.models} conditions={CONDITIONS}+B-DET seed={SEED}")
    run126.Caller = seeded
    stop = threading.Event()
    th = threading.Thread(target=progress, args=(run_dir, stop, a.progress_min * 60), daemon=True)
    th.start()
    t0 = time.time()
    try:
        for m in a.models:
            log(run_dir, f"model {m} start")
            run126.run_template(SimpleNamespace(models=[m]), rows, CONDITIONS, run_dir)
            (run_dir / f"RUN_CONFIG_{m}.json").write_text((run_dir / "RUN_CONFIG.json").read_text())
            log(run_dir, f"model {m} finished")
    finally:
        stop.set()
    out = read_jsonl(run_dir / "outcomes.jsonl")
    errs = [o for o in out if o.get("errors")]
    trunc = sum(1 for o in errs for e in o["errors"] if "INCOMPLETE" in str(e))
    log(run_dir, f"FINISHED rows={len(out)} rows_with_call_errors={len(errs)} truncation_errors={trunc} wall_h={(time.time() - t0) / 3600:.2f}")


if __name__ == "__main__":
    main()
