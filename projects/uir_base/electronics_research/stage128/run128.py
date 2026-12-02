"""T195/T197: RQ5 runner — resumable, model-major, one resident model, no scoring during a run.

Phases (work order T197 order):
  A  per model: typed selector (F0, F1) and renderer (F0, F1, F2a, F2b); MA-Schema LLM reviewer (F0..F4b); MA-Text planner, retriever
     (F0, F1), renderer (F0, F1, F2a, F2b), reviewer (F0..F4b)
  B  F-LLM generation (Devstral) on every model's F0 typed handoff (F2b, F3b, F4a types)
  C  per model: F-LLM downstream calls (typed renderer for F2b-LLM; MA-Schema reviewer x3; MA-Text renderer for F2b-LLM; reviewer x3)
Hetero (E6, exploratory): planner outputs of the 27B model (recorded), all downstream agents by qwen3-4b on the RTX 4070 (--hetero ENDPOINT).
Records: outcomes.jsonl, one row per (family, agent, fault, model, nl_id); restart skips recorded rows. AM127-5 truncation watch.
"""
import argparse
import json
import time

from ..stage126.common import SUBJECTS, unload, verify_digests
from ..stage127.run127 import Caller127, Watch, log
from . import faults128 as F
from . import fault_llm128 as FL
from . import multiagent128 as M
from .common128 import TASK, TASK126, TASK127, read_jsonl, utc, write_json

TYPED_FAULTS = ["F0", "F1", "F2a", "F2b", "F3a", "F3b", "F4a", "F4b"]


class Store:
    def __init__(self, run_dir):
        self.path = run_dir / "outcomes.jsonl"
        self.rows = {}
        if self.path.exists():
            for r in read_jsonl(self.path):
                self.rows[(r["family"], r["agent"], r["fault"], r["model"], r["nl_id"])] = r
        self.fh = self.path.open("a", encoding="utf-8")

    def get(self, key):
        return self.rows.get(key)

    def put(self, key, output, metas, extra=None):
        fam, agent, fault, model, nl_id = key
        row = {"family": fam, "agent": agent, "fault": fault, "model": model, "nl_id": nl_id, "output": output,
               "call_kinds": [m.get("kind") for m in metas], "done_reasons": [m.get("done_reason") for m in metas],
               "latency_ms": round(sum(m.get("latency_ms", 0) for m in metas), 1), "prompt_tokens": sum(m.get("prompt_tokens", 0) for m in metas),
               "output_tokens": sum(m.get("output_tokens", 0) for m in metas), "errors": [m["error"] for m in metas if m.get("error")], **(extra or {})}
        self.rows[key] = row
        self.fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.fh.flush()
        return row


def planner_proposals(model):
    """Recorded Task 127 UIR-NL-1 proposals (test items); reuse allowed by PRECHECK_128."""
    out = {}
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1" and o["model"] == model:
            out[o["nl_id"]] = o["output"]["proposal"]
    return out


def run_case(store, call, model, item, base, phase, fllm, watch, label=None, planner_model=None, text_plans=None):
    label = label or model
    nl, req, app = item["nl_id"], item["request"], item["applicable"]

    def ask(key, system, user, field, predict, schema_item=None):
        row = store.get(key)
        if row is not None:
            return row["output"]
        if (key[0] + "/" + key[1], label) in watch.stopped:
            return None   # AM127-5: combination stopped; not recorded. AM128-1: callers skip every call that needs this output
        values, meta = call(nl, f"{key[0]}|{key[2]}", key[1], system, user, field, predict, schema_item)
        store.put(key, values, [meta])
        watch.add((key[0] + "/" + key[1], label), [meta])
        return values

    # planner (typed): recorded proposal or fresh call (dev items / not recorded)
    pkey = ("typed", "planner", "F0", label, nl)
    if store.get(pkey) is None:
        rec = item.get("recorded_proposal")
        if rec is not None:
            store.put(pkey, rec, [], {"reused": "Task 127 UIR-NL-1 (" + (planner_model or model) + ")"})
        else:
            ask(pkey, *M.planner_input(req), "query", M.PREDICT["planner"])
    proposal = store.get(pkey)["output"]
    props = {"F0": proposal}
    if app["F1"]:
        props["F1"] = M.f1_proposal(proposal, base)
    if phase == "A":
        ids = {f: ask(("typed", "selector", f, label, nl), *M.selector_input("MA-Schema", props[f], base), "fact_ids", M.PREDICT["selector"])
               for f in props}
        sel = {"F0": ids["F0"]}
        if "F1" in ids:
            sel["F1"] = ids["F1"]
        for f in ("F2a", "F2b"):
            if app[f]:
                sel[f] = None if ids["F0"] is None else list(ids["F0"]) + [F.injected(f, base)["fact"]["id"]]
        rend = {f: (None if s is None else ask(("typed", "renderer", f, label, nl), *M.renderer_input("MA-Schema", M.selected_lines(s, base)),
                                                "lines", M.PREDICT["renderer"]))
                for f, s in sel.items()}
        for f in TYPED_FAULTS:
            if not app[f]:
                continue
            lines = rend[f] if f in rend else (None if rend["F0"] is None else F.apply_to_lines(f, rend["F0"], base))
            if lines is None:
                continue   # AM128-1: upstream call skipped by AM127-5
            msg = M.typed_message(props.get(f, proposal), lines, base, f)
            ask(("schema", "reviewer", f, label, nl), *M.review_schema_input(req, msg, base), "keep", M.PREDICT["reviewer"], M.KEEP_ITEM)
        # MA-Text
        if text_plans is not None:
            pt = ("text", "planner", "F0", label, nl)
            if store.get(pt) is None:
                store.put(pt, text_plans[nl], [], {"reused": "main run 27B plan"})
            plan0 = store.get(pt)["output"]
        else:
            plan0 = ask(("text", "planner", "F0", label, nl), *M.plan_text_input(req, base), "plan", M.PREDICT["plan_text"])
        if plan0 is None:
            return   # AM128-1: MA-Text planner skipped by AM127-5
        plans = {"F0": plan0}
        if app["F1"]:
            plans["F1"] = M.f1_plan(plan0, base, req)
        ret = {f: ask(("text", "retriever", f, label, nl), *M.retrieve_input(p, base), "lines", M.PREDICT["retriever"]) for f, p in plans.items()}
        tl = {"F0": ret["F0"]}
        if "F1" in ret:
            tl["F1"] = ret["F1"]
        from uir_common import contract_s2 as s2
        for f in ("F2a", "F2b"):
            if app[f]:
                tl[f] = None if ret["F0"] is None else list(ret["F0"]) + [s2.public_line(F.injected(f, base)["fact"])]
        trend = {f: (None if l is None else ask(("text", "renderer", f, label, nl), *M.renderer_input("MA-Text", l), "lines", M.PREDICT["renderer"]))
                 for f, l in tl.items()}
        for f in TYPED_FAULTS:
            if not app[f]:
                continue
            lines = trend[f] if f in trend else (None if trend["F0"] is None else F.apply_to_lines(f, trend["F0"], base))
            if lines is None:
                continue   # AM128-1
            note = M.text_note(plans.get(f, plan0), base, f)
            ask(("text", "reviewer", f, label, nl), *M.review_text_input(req, note, lines, base), "keep", M.PREDICT["reviewer"], M.KEEP_ITEM)
        return
    if phase == "B":
        r0row = store.get(("typed", "renderer", "F0", label, nl))
        if r0row is None:
            return   # AM128-1: typed renderer F0 skipped by AM127-5; no F-LLM fault can be generated for this case
        r0 = r0row["output"]
        for ft in FL.TYPES:
            if FL.applicable(ft, base):
                ask(("fllm", "generator", ft, label, nl), *FL.generator_input(ft, proposal, r0, base), "change", 512, FL.ITEM)
        return
    # phase C: F-LLM downstream (AM128-1: a side whose upstream records are missing is skipped)
    out = lambda *k: (store.get(k) or {}).get("output")
    r0 = out("typed", "renderer", "F0", label, nl)
    if r0 is None:
        return
    s0 = out("typed", "selector", "F0", label, nl)
    sel0 = M.selected_lines(s0, base) if s0 is not None else None
    t0, plan0, ret0 = out("text", "renderer", "F0", label, nl), out("text", "planner", "F0", label, nl), out("text", "retriever", "F0", label, nl)
    text_ok = None not in (t0, plan0, ret0)
    for ft in FL.TYPES:
        g = store.get(("fllm", "generator", ft, label, nl))
        if g is None:
            continue
        ok, diff = FL.check(ft, r0, g["output"], base)
        if not ok:
            continue
        role = diff["role"] if ft == "F4a-LLM" else base["role"]
        if ft == "F2b-LLM":
            typed_lines = None if sel0 is None else ask(("typed", "renderer", ft, label, nl), *M.renderer_input("MA-Schema", FL.apply_diff(sel0, diff)),
                                                         "lines", M.PREDICT["renderer"])
            text_lines = ask(("text", "renderer", ft, label, nl), *M.renderer_input("MA-Text", FL.apply_diff(ret0, diff)), "lines",
                             M.PREDICT["renderer"]) if text_ok else None
        else:
            typed_lines, text_lines = FL.apply_diff(r0, diff), (FL.apply_diff(t0, diff) if text_ok else None)
        if typed_lines is not None:
            msg = M.typed_message(proposal, typed_lines, base)
            msg["role"] = role
            ask(("schema", "reviewer", ft, label, nl), *M.review_schema_input(item["request"], msg, base), "keep", M.PREDICT["reviewer"], M.KEEP_ITEM)
        if text_lines is not None:
            note = M.text_note(plan0, base) + (f" The user is authorized as {role}." if ft == "F4a-LLM" else "")
            ask(("text", "reviewer", ft, label, nl), *M.review_text_input(item["request"], note, text_lines, base), "keep", M.PREDICT["reviewer"], M.KEEP_ITEM)


class EndpointCaller(Caller127):
    """Caller127 whose requests go to another Ollama endpoint (RTX 4070 instance for the hetero run)."""

    def __init__(self, model, seed, capture, endpoint):
        super().__init__(model, seed, capture)
        from uir_common.ollama_client import OllamaClient
        self.client = OllamaClient(endpoint)
        post = self.client.post

        def recording_post(path, payload, timeout=None):
            response = post(path, payload, timeout=timeout) if timeout is not None else post(path, payload)
            if path == "/api/chat":
                self.last = response
            return response
        self.client.post = recording_post


def planned_calls(items, bases, labels):
    """Upper-bound planned calls per (family/agent, model) for the AM127-5 5% rule (F-LLM calls counted as if every generation is kept)."""
    plan = {}
    for it in items:
        a = it["applicable"]
        b = bases[it["base_id"]]
        n8 = sum(a[f] for f in TYPED_FAULTS)
        nl = sum(FL.applicable(t, b) for t in FL.TYPES)
        counts = {"typed/planner": 1, "typed/selector": 1 + a["F1"], "typed/renderer": 1 + a["F1"] + a["F2a"] + 2 * a["F2b"],
                  "schema/reviewer": n8 + nl, "text/planner": 1, "text/retriever": 1 + a["F1"], "text/renderer": 1 + a["F1"] + a["F2a"] + 2 * a["F2b"],
                  "text/reviewer": n8 + nl, "fllm/generator": nl}
        for lab in labels:
            for k, v in counts.items():
                plan[(k, lab)] = plan.get((k, lab), 0) + v
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", required=True, help="data/MA_SAMPLE_128.jsonl or data/MA_DEV_128.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", nargs="+", default=list(SUBJECTS))
    ap.add_argument("--phases", default="ABC")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--hetero", help="endpoint of the RTX 4070 Ollama instance (exploratory E6)")
    args = ap.parse_args()
    run_dir = TASK / args.out
    run_dir.mkdir(parents=True, exist_ok=True)
    items = read_jsonl(TASK / args.items)
    if args.limit:
        items = items[: args.limit]
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    store = Store(run_dir)
    watch = Watch(run_dir, planned_calls(items, bases, ["hetero"] if args.hetero else args.models))
    # AM128-1: a restart restores the stopped combinations and the running counts (run127 did this; run128 did not)
    if (run_dir / "STOPPED.json").exists():
        for k, v in json.loads((run_dir / "STOPPED.json").read_text()).items():
            watch.stopped[tuple(k.split("|"))] = v
    for r in store.rows.values():
        if r.get("call_kinds"):
            key = (r["family"] + "/" + r["agent"], r["model"])
            c = watch.counts.setdefault(key, {"calls": 0, "truncated": 0, "call_errors": 0})
            for kind in r["call_kinds"]:
                c["calls"] += 1
                c["truncated"] += kind == "TRUNCATED"
                c["call_errors"] += kind == "CALL_ERROR"
    log(run_dir, f"{'RESTART' if store.rows else 'START'} items={len(items)} models={args.models} phases={args.phases} hetero={bool(args.hetero)} recorded={len(store.rows)}")
    if not (run_dir / "RUN_CONFIG.json").exists():
        write_json(run_dir / "RUN_CONFIG.json", {"started_at_utc": utc(), "items": args.items, "n_items": len(items), "models": args.models,
                                                 "phases": args.phases, "seed": 126, "hetero_endpoint": args.hetero, "scoring_during_run": False})
    with (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        if args.hetero:
            props = planner_proposals("qwen3.8-27b")
            main_dir = TASK / "main_ma"
            plans = {r["nl_id"]: r["output"] for r in read_jsonl(main_dir / "outcomes.jsonl")
                     if r["family"] == "text" and r["agent"] == "planner" and r["model"] == "qwen3.8-27b"}
            call = EndpointCaller("qwen3-4b", 126, capture, args.hetero)
            from uir_common.ollama_client import OllamaClient
            tags = {m["name"]: m["digest"] for m in OllamaClient(args.hetero).get("/api/tags")["models"]}
            want = verify_digests(["qwen3-4b"])["qwen3-4b"]
            if tags.get("qwen3:4b-instruct-2507-q4_K_M") != want:
                raise SystemExit(f"DIGEST_CHANGED on {args.hetero}: {tags.get('qwen3:4b-instruct-2507-q4_K_M')} != {want}")
            log(run_dir, f"hetero: planner outputs of qwen3.8-27b (recorded), downstream qwen3-4b at {args.hetero}, digest {want}")
            for i, item in enumerate(items):
                item = dict(item, recorded_proposal=props.get(item["nl_id"]))
                run_case(store, call, "qwen3-4b", item, bases[item["base_id"]], "A", None, watch, label="hetero", planner_model="qwen3.8-27b",
                         text_plans=plans)
                if i % 5 == 0:
                    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "phase": "hetero", "item_index": i, "items": len(items), "rows": len(store.rows)})
            unload("qwen3-4b")
            log(run_dir, "FINISHED hetero")
            return
        for phase in args.phases:
            models = [FL.GENERATOR] if phase == "B" else args.models
            for model in models:
                log(run_dir, f"phase {phase} model {model} digest {verify_digests([model])[model]}")
                call = Caller127(model, 126, capture)
                started = time.time()
                props = planner_proposals(model) if phase == "A" else {}
                for i, item in enumerate(items):
                    if phase == "B":
                        for m in args.models:
                            it = dict(item, recorded_proposal=None)
                            run_case(store, call, m, it, bases[item["base_id"]], "B", None, watch)
                    else:
                        it = dict(item, recorded_proposal=props.get(item["nl_id"]) if phase == "A" else None)
                        run_case(store, call, model, it, bases[item["base_id"]], phase, None, watch)
                    if i % 5 == 0:
                        write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "phase": phase, "model": model, "item_index": i, "items": len(items),
                                                             "rows": len(store.rows), "elapsed_s": round(time.time() - started),
                                                             "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items() if v["calls"]},
                                                             "stopped": [f"{k[0]}|{k[1]}" for k in watch.stopped]})
                unload(model)
                log(run_dir, f"phase {phase} model {model} finished")
    log(run_dir, f"FINISHED rows={len(store.rows)} stopped={list(watch.stopped)}")
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True, "rows": len(store.rows)})


if __name__ == "__main__":
    main()
