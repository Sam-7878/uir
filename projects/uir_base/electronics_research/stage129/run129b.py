"""T212/T216 (129b) planner runs: PARA-129 + MULTI-129 x {P-a, S0, GATE}, V2 on PARA-129 + OOS-128; model-major, resumable.

  P-a   frozen planner prompt v2 (stage128 planner_variants128, unchanged)
  S0    frozen 128b query-list variant (unchanged)
  GATE  the frozen P-J v4 request-type item only (finite_choice128 SYSTEM, prefix and options; one-token label scores, Ollama logprobs)
  V2    exploratory: the P-a prompt plus the DICT_129 words of each metric and parent (schema and validator unchanged)
AM127-5 watch per (variant, model). The AM128-2 re-run is a separate module (rerun128_129.py).
"""
import argparse
import json
import time

import yaml

from ..stage126.common import SUBJECTS, schema_for, unload, verify_digests
from ..stage126.conditions_nl import PLANNER_SYSTEM
from ..stage127.run127 import Watch, log
from ..stage128 import finite_choice128 as FC
from ..stage128.planner_variants128 import RawCaller, run_variant
from .common129 import TASK, TASK126, TASK128, read_jsonl, utc, warm, write_json

CALLS = {"P-a": 1, "S0": 1, "GATE": 1, "V2": 1}


def v2_system():
    d = yaml.safe_load(open(TASK / "resources/DICT_129.yaml", encoding="utf-8"))
    leaf = "; ".join(f"{c['metric']}: " + ", ".join(t["term"] for t in c["terms_en"] + c["terms_ko"]) for c in d["leaf"] if c["terms_en"] + c["terms_ko"])
    par = "; ".join(f"{', '.join(p['children'])}: " + ", ".join(t["term"] for t in p["terms_en"] + p["terms_ko"]) for p in d["parent"]
                    if p["terms_en"] + p["terms_ko"])
    return (PLANNER_SYSTEM + " Words that name a metric: " + leaf + ". Words that name only a group of metrics (ask for clarification if "
            "only these occur): " + par + ".")


def gate(item, call):
    user = FC._prefix(item["request"]) + FC._item_text("What kind of question is this?", [d for _, d in FC.REQUEST_TYPES])
    content, response, meta = call(item["nl_id"], "GATE", "request_type", FC.SYSTEM, user, 1, None, {"logprobs": True, "top_logprobs": 20}, False)
    probs, mass, missing = FC.label_probs(response, len(FC.REQUEST_TYPES))
    return {"probs": probs, "label_mass": mass, "missing": missing}, [meta]


def run_one(variant, item, base, call):
    if variant in ("P-a", "S0"):
        r = run_variant(variant, item, base, call)
        return r, r.pop("calls")
    if variant == "GATE":
        return gate(item, call)
    content, _, meta = call(item["nl_id"], "V2", "planner", v2_system(), json.dumps({"question": item["request"]}, ensure_ascii=False), 128,
                            schema_for("query"))
    try:
        q = json.loads(content)["query"] if meta["kind"] == "OK" else None
    except (ValueError, KeyError, TypeError):
        q = None
    return {"proposals": [q] if q else [], "format_failure": meta["kind"] != "OK"}, [meta]


def plan_items(plan):
    if plan == "dev_smoke":
        para = read_jsonl(TASK / "data/PARA_DEV_129.jsonl")
        oos = read_jsonl(TASK128 / "data/OOS_DEV_128.jsonl")
        return [("P-a", para), ("S0", para), ("GATE", para), ("V2", para + oos)]
    para = read_jsonl(TASK / "data/PARA_129.jsonl")
    multi = read_jsonl(TASK / "data/MULTI_129.jsonl")
    oos = read_jsonl(TASK128 / "data/OOS_128.jsonl")
    return [("P-a", para + multi), ("S0", para + multi), ("GATE", para + multi), ("V2", para + oos)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", choices=("dev_smoke", "main"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", nargs="+", default=list(SUBJECTS))
    ap.add_argument("--variants", nargs="+", default=["P-a", "S0", "GATE", "V2"])
    a = ap.parse_args()
    run = TASK / a.out
    run.mkdir(parents=True, exist_ok=True)
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    plan = [(v, items) for v, items in plan_items(a.plan) if v in a.variants]
    out_path = run / "outcomes.jsonl"
    done = {(o["model"], o["variant"], o["nl_id"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    watch = Watch(run, {(v, m): len(i) * CALLS[v] for m in a.models for v, i in plan})
    if (run / "STOPPED.json").exists():
        for k, val in json.loads((run / "STOPPED.json").read_text()).items():
            watch.stopped[tuple(k.split("|"))] = val
    for o in read_jsonl(out_path) if out_path.exists() else []:
        watch.add((o["variant"], o["model"]), [{"kind": k} for k in o.get("call_kinds", [])])
    log(run, ("RESTART" if done else "START") + f" plan={a.plan} models={a.models} items={ {v: len(i) for v, i in plan} }")
    if not (run / "RUN_CONFIG.json").exists():
        write_json(run / "RUN_CONFIG.json", {"started_at_utc": utc(), "plan": a.plan, "models": a.models, "variants": {v: len(i) for v, i in plan},
                                             "seed": 126, "scoring_during_run": False, "v2_system_prompt": v2_system()})
    t0 = time.time()
    with out_path.open("a", encoding="utf-8") as out, (run / "captures.jsonl").open("a", encoding="utf-8") as cap:
        for m in a.models:
            if all((m, v, i["nl_id"]) in done for v, items in plan for i in items):
                continue
            log(run, f"model {m} digest {verify_digests([m])[m]}")
            warm(m, lambda s: log(run, s))
            call = RawCaller(m, 126, cap)
            for v, items in plan:
                for idx, it in enumerate(items):
                    if (m, v, it["nl_id"]) in done or (v, m) in watch.stopped:
                        continue
                    r, metas = run_one(v, it, bases[it["base_id"]], call)
                    out.write(json.dumps({"model": m, "variant": v, "nl_id": it["nl_id"], "output": r, "call_kinds": [x["kind"] for x in metas],
                                          "latency_ms": round(sum(x["latency_ms"] for x in metas), 1)}, ensure_ascii=False) + "\n")
                    out.flush()
                    watch.add((v, m), metas)
                    if idx % 20 == 0:
                        write_json(run / "STATUS.json", {"updated_at_utc": utc(), "model": m, "variant": v, "index": idx, "items": len(items),
                                                         "elapsed_s": round(time.time() - t0), "stopped": [f"{x}|{y}" for x, y in watch.stopped]})
            unload(m)
            log(run, f"model {m} finished")
    log(run, f"FINISHED stopped={list(watch.stopped)}")


if __name__ == "__main__":
    main()
