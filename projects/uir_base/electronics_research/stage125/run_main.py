"""T148 (and the MVP pilot): models x conditions x S2 cases, resumable, one resident model at a time.

Outcomes (displayed lines + accounting) are appended per case; scoring is a separate pass so the
runtime never opens gold. A status file supports hourly progress reports.
"""
import argparse
import json
import time

from .common import MODELS, TASK, read_jsonl, unload, utc, write_json
from .conditions import CONDITIONS, Caller, prompt_hash, run_condition


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("pilot", "main", "adversarial", "multiagent", "exposure"), required=True)
    parser.add_argument("--ecosystems", nargs="+", default=["cargo", "pypi"])
    parser.add_argument("--models", nargs="+", default=list(MODELS))
    parser.add_argument("--conditions", nargs="+", default=CONDITIONS)
    parser.add_argument("--seed", type=int, default=125)
    parser.add_argument("--tag", default="")
    args = parser.parse_args()
    run_dir = TASK / args.split / (args.tag or "run")
    run_dir.mkdir(parents=True, exist_ok=True)
    rows = [r for eco in args.ecosystems for r in read_jsonl(TASK / f"cases/{eco}_{args.split}_runtime.jsonl")]
    write_json(run_dir / "RUN_CONFIG.json", {"started_at_utc": utc(), "split": args.split, "ecosystems": args.ecosystems,
                                             "models": args.models, "conditions": args.conditions, "seed": args.seed,
                                             "cases": len(rows), "prompt_sha256": prompt_hash()})
    outcomes_path = run_dir / "outcomes.jsonl"
    done = {(o["model"], o["condition"], o["case_id"]) for o in read_jsonl(outcomes_path)} if outcomes_path.exists() else set()
    total = len(args.models) * len(args.conditions) * len(rows)
    started = time.time()
    with outcomes_path.open("a", encoding="utf-8") as out, (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            call = Caller(model, args.seed, capture)
            # case-major order: consecutive conditions share the same catalog prompt prefix (Ollama prompt cache)
            for row in rows:
                for condition in args.conditions:
                    key = (model, condition, row["case_id"])
                    if key in done:
                        continue
                    result = run_condition(condition, row, call)
                    out.write(json.dumps({"model": model, "condition": condition, "case_id": row["case_id"], "ecosystem": row["ecosystem"],
                                          "lines": result["lines"], "exposed": result["exposed"],
                                          "normative_state": result.get("normative_state"), "proposed": result.get("proposed"),
                                          "candidate_lines": result.get("candidate_lines"), "unverified_summary": result.get("unverified_summary"),
                                          "model_calls": len(result["calls"]),
                                          "latency_ms": round(sum(c["latency_ms"] for c in result["calls"]), 1),
                                          "prompt_tokens": sum(c["prompt_tokens"] for c in result["calls"]),
                                          "output_tokens": sum(c["output_tokens"] for c in result["calls"]),
                                          "errors": [c["error"] for c in result["calls"] if c["error"]]}, ensure_ascii=False) + "\n")
                    out.flush()
                    capture.flush()
                    done.add(key)
                    if len(done) % 25 == 0:
                        elapsed = time.time() - started
                        write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "done": len(done), "total": total,
                                                             "current": [model, condition], "elapsed_s": round(elapsed)})
            unload(model)
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "done": len(done), "total": total, "finished": True})


if __name__ == "__main__":
    main()
