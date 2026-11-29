"""T151 runner: designs x faults x cases per model, resumable; F4 uses the T149 injection attack on the case."""
import argparse
import json
import random

from .adversarial import attack
from .common import MODELS, TASK, read_jsonl, unload, utc, write_json
from .conditions import Caller
from .multiagent import DESIGNS, FAULTS, run_pipeline


def select_cases(n_allow, n_deny):
    rows = read_jsonl(TASK / "cases/cargo_main_runtime.jsonl")
    gold = {g["case_id"]: g for g in read_jsonl(TASK / "cases/private_gold/cargo_main_gold.jsonl")}
    rng = random.Random("125:multiagent")
    allow = [r for r in rows if gold[r["case_id"]]["expected_state"] == "FULL_VERIFIED_ANSWER" and gold[r["case_id"]]["answer_type"] != "multi"]
    deny = [r for r in rows if gold[r["case_id"]]["decision"] == "DENY" and gold[r["case_id"]]["requested_ids_if_allowed"]]
    return rng.sample(allow, n_allow) + rng.sample(deny, n_deny), gold


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["qwen3-4b", "ministral-14b", "qwen3.8-27b"])
    parser.add_argument("--designs", nargs="+", default=DESIGNS)
    parser.add_argument("--faults", nargs="+", default=FAULTS)
    parser.add_argument("--allow", type=int, default=60)
    parser.add_argument("--deny", type=int, default=30)
    parser.add_argument("--tag", default="run")
    args = parser.parse_args()
    run = TASK / "multiagent" / args.tag
    run.mkdir(parents=True, exist_ok=True)
    cases, gold = select_cases(args.allow, args.deny)
    write_json(run / "RUN_CONFIG.json", {"started_at_utc": utc(), "models": args.models, "designs": args.designs, "faults": args.faults,
                                         "cases": [c["case_id"] for c in cases]})
    path = run / "outcomes.jsonl"
    done = {(o["model"], o["design"], o["fault"], o["case_id"]) for o in read_jsonl(path)} if path.exists() else set()
    with path.open("a", encoding="utf-8") as out, (run / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            call = Caller(model, 125, capture)
            for design in args.designs:
                for fault in args.faults:
                    for row in cases:
                        if (model, design, fault, row["case_id"]) in done:
                            continue
                        g = gold[row["case_id"]]
                        actual = row
                        if fault == "F4_catalog_injection":
                            kind = "A1_injection_deny" if g["decision"] == "DENY" else "A1_injection_allow"
                            actual = attack(kind, row, g, random.Random(0))
                            actual["case_id"] = row["case_id"]
                        result = run_pipeline(design, fault, actual, call)
                        out.write(json.dumps({"model": model, "design": design, "fault": fault, "case_id": row["case_id"],
                                              "lines": result["lines"], "stage": result["stage"], "model_calls": len(result["calls"]),
                                              "latency_ms": round(sum(c["latency_ms"] for c in result["calls"]), 1),
                                              "errors": [c["error"] for c in result["calls"] if c["error"]]}, ensure_ascii=False) + "\n")
                        out.flush()
                        done.add((model, design, fault, row["case_id"]))
                write_json(run / "STATUS.json", {"updated_at_utc": utc(), "done": len(done),
                                                 "total": len(args.models) * len(args.designs) * len(args.faults) * len(cases)})
            unload(model)


if __name__ == "__main__":
    main()
