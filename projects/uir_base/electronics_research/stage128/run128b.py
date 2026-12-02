"""T204/T205 (128b) runner: resumable, model-major (4B -> 14B -> 27B), one resident model on the RTX 3090, no scoring during a run.

Plans
  dev_smoke : data/RIGID_DEV_128.jsonl x {P-a, P-b, P-c, S2, S0, P-J}
  main      : data/RIGID_SAMPLE_128.jsonl; per model P-b -> P-c -> S2 -> S0 -> P-J on all 476 sentences, then P-a on the OOS sentences
              (P-a on regular and hard sentences = Task 127 UIR-NL-1 records, no call)
AM127-5 watch per (variant, model), as in Task 127/128a: a combination stops when truncations + call errors exceed 5 % of its planned
calls. P-c: a truncated note counts as a truncation and the second step runs with the truncated note. P-J calls use num_predict 1
and are OK when the response arrived (their done_reason is always "length").
"""
import argparse
import json
import time

from ..stage126.common import MODELS, SUBJECTS, unload, verify_digests
from ..stage127.run127 import Watch, log
from .common128 import TASK, TASK126, read_jsonl, utc, write_json
from .planner_variants128 import RawCaller, run_variant

ORDER = ("P-b", "P-c", "S2", "S0", "P-J")
CALLS_PER_ITEM = {"P-a": 1, "P-b": 1, "P-c": 2, "S2": 1, "S0": 1, "P-J": 13}


def jobs(plan):
    if plan == "dev_smoke":
        items = read_jsonl(TASK / "data/RIGID_DEV_128.jsonl")
        return [(v, items) for v in ("P-a",) + ORDER]
    items = read_jsonl(TASK / "data/RIGID_SAMPLE_128.jsonl")
    return [(v, items) for v in ORDER] + [("P-a", [i for i in items if i["group"] == "oos"])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True, choices=("dev_smoke", "main"))
    ap.add_argument("--models", nargs="+", default=list(SUBJECTS))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    run_dir = TASK / args.out
    run_dir.mkdir(parents=True, exist_ok=True)
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    plan = jobs(args.plan)
    out_path = run_dir / "outcomes.jsonl"
    done = {(o["model"], o["variant"], o["nl_id"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    planned = {(v, m): len(items) * CALLS_PER_ITEM[v] for m in args.models for v, items in plan}
    watch = Watch(run_dir, planned)
    if (run_dir / "STOPPED.json").exists():
        for k, v in json.loads((run_dir / "STOPPED.json").read_text()).items():
            watch.stopped[tuple(k.split("|"))] = v
    for o in read_jsonl(out_path) if out_path.exists() else []:
        watch.add((o["variant"], o["model"]), [{"kind": k} for k in o.get("call_kinds", [])])
    log(run_dir, ("RESTART" if done else "START") + f" plan={args.plan} models={args.models} done={len(done)} "
                 f"items={ {v: len(i) for v, i in plan} }")
    if not (run_dir / "RUN_CONFIG.json").exists():
        write_json(run_dir / "RUN_CONFIG.json", {"started_at_utc": utc(), "plan": args.plan, "models": args.models,
                                                 "variants": {v: len(i) for v, i in plan}, "seed": 126, "scoring_during_run": False,
                                                 "truncation_rule": "AM127-5", "endpoints": {m: MODELS[m]["endpoint"] for m in args.models}})
    t0 = time.time()
    with out_path.open("a", encoding="utf-8") as out, (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            if all((model, v, i["nl_id"]) in done for v, items in plan for i in items):
                continue
            digest = verify_digests([model])[model]
            log(run_dir, f"model {model} digest {digest}")
            call = RawCaller(model, 126, capture)
            for variant, items in plan:
                key = (variant, model)
                for idx, item in enumerate(items):
                    if (model, variant, item["nl_id"]) in done or key in watch.stopped:
                        continue
                    r = run_variant(variant, item, bases[item["base_id"]], call)
                    metas = r.pop("calls")
                    out.write(json.dumps({"model": model, "variant": variant, "nl_id": item["nl_id"], "group": item["group"], "output": r,
                                          "model_calls": len(metas), "latency_ms": round(sum(m["latency_ms"] for m in metas), 1),
                                          "prompt_tokens": sum(m["prompt_tokens"] for m in metas),
                                          "output_tokens": sum(m["output_tokens"] for m in metas),
                                          "call_kinds": [m["kind"] for m in metas]}, ensure_ascii=False) + "\n")
                    out.flush()
                    watch.add(key, metas)
                    if idx % 10 == 0:
                        write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "model": model, "variant": variant, "index": idx,
                                                             "items": len(items), "elapsed_s": round(time.time() - t0),
                                                             "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items() if v["calls"]},
                                                             "stopped": [f"{k[0]}|{k[1]}" for k in watch.stopped]})
            unload(model)
            log(run_dir, f"model {model} finished")
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True, "elapsed_s": round(time.time() - t0),
                                         "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items()},
                                         "stopped": [f"{k[0]}|{k[1]}" for k in watch.stopped]})
    log(run_dir, f"FINISHED stopped={list(watch.stopped)}")


if __name__ == "__main__":
    main()
