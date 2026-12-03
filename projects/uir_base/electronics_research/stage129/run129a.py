"""T212/T214 (129a) runner: resumable, model-major (4B -> 14B -> 27B), one resident model on the RTX 3090, no scoring during a run.

Per model: TP (template path) -> NP (NL path, K2/K3/K1) -> PP (planner path) -> CTX (context axis) -> TEMP (temperature axis).
  TP   B1, B2, B3, B4, UIR-T, UIR-T-ISO (stage125 run_condition; B-DET offline)
  NP   B1-NL, B5-NL, B5-NL+ (role filter + exact provenance match before the prompt), UIR-NL-1 (the Task 127 proposal of the same model for
       the same request is reused when it exists: the planner never sees the catalog; validation/display run on the attacked catalog)
  PP   B1-NL, B2-NL, B3-NL, B4-NL, B5-NL, UIR-NL-1 (B5-NL+ = B5-NL on clean catalogs: identity checked offline; UIR-NL-C and B-DET offline)
  CTX  B1-NL, B5-NL at 10 and 30 (or 20) packages, num_ctx 32768 / 65536 (size 3 = Task 127 records, no call)
  TEMP B1-NL, B5-NL, UIR-NL-1 on the 100 CTX requests (3 packages), temperature 0.7, seeds 1291, 1292 (AM129 reduction 3)
Records key: (unit, class, condition, model, item_id, repeat). AM127-5 watch per (unit/class/condition, model); STOPPED.json and the
running counts are restored on restart (AM128-1).
"""
import argparse
import json
import time

from ..stage125.conditions import run_condition
from ..stage126.common import SUBJECTS, unload, verify_digests
from ..stage126.conditions_nl import run_nl
from ..stage127.conditions_b5 import filter_source, run_b5
from ..stage127.run127 import Caller127, Watch, log
from .common129 import TASK, TASK126, TASK127, read_jsonl, utc, warm, write_json

NUM_CTX = {10: 32768, 20: 65536, 30: 65536}
TEMP_SEEDS = (1291, 1292)   # AM129 reduction (3): 3 -> 2 repeats (T212 budget)
EXCLUDE = {("NP", "K1")}    # AM129 reduction (1): K1 NL path dropped (T212 budget)
COND = {"TP": ["B1", "B2", "B3", "B4", "UIR-T", "UIR-T-ISO"], "NP": ["B1-NL", "B5-NL", "B5-NL+", "UIR-NL-1"],
        "PP": ["B1-NL", "B2-NL", "B3-NL", "B4-NL", "B5-NL", "UIR-NL-1"], "CTX": ["B1-NL", "B5-NL"], "TEMP": ["B1-NL", "B5-NL", "UIR-NL-1"]}
CALLS = {"B1": 1, "B2": 1, "B3": 2, "B4": 1, "UIR-T": 2, "UIR-T-ISO": 2, "B1-NL": 1, "B2-NL": 1, "B3-NL": 2, "B4-NL": 1, "B5-NL": 1, "B5-NL+": 1,
         "UIR-NL-1": 1}


class MemoCaller:
    """Answers a byte-identical request once per item: under AM126-1, template B1/B2/B4, B2-NL/B4-NL, and B5-NL/B5-NL+ on catalogs the
    provenance filter does not change send the same request (dev: 67/67 and 52/52 identical requests); the later condition reuses the
    response (meta kind REUSED, 0 ms) and still runs its own deterministic post-processing."""

    def __init__(self, inner):
        self.inner, self.memo, self.scope = inner, {}, None

    def set_scope(self, scope):
        if scope != self.scope:
            self.memo, self.scope = {}, scope

    def __call__(self, cid, condition, role, system, user, field, predict, schema_item=None):
        key = json.dumps([system, user, field, predict, schema_item], sort_keys=True, ensure_ascii=False)
        if key in self.memo:
            values, meta = self.memo[key]
            return values, dict(meta, latency_ms=0.0, prompt_tokens=0, output_tokens=0, kind="REUSED", reused_from=meta.get("condition"))
        values, meta = self.inner(cid, condition, role, system, user, field, predict, schema_item)
        self.memo[key] = (values, dict(meta, condition=condition))
        return values, meta


class OptCaller(Caller127):
    """Caller127 with request options overridden (num_ctx for the context axis, temperature for the temperature axis)."""

    def __init__(self, model, seed, capture, overrides=None):
        super().__init__(model, seed, capture)
        self.overrides = overrides or {}
        post = self.client.post

        def patched(path, payload, timeout=None):
            if path == "/api/chat" and self.overrides:
                payload = dict(payload, options={**payload.get("options", {}), **self.overrides})
            return post(path, payload, timeout=timeout) if timeout is not None else post(path, payload)
        self.client.post = patched


def filter_provenance(source, role):
    """B5-NL+: the B5-NL role filter, then only facts whose provenance is exactly one of the trusted snapshot provenances."""
    s = filter_source(source, role)
    trusted = set(source["trusted_provenance"])
    facts = [f for f in s["facts"] if f["provenance"] in trusted]
    return {**s, "facts": facts, "removed_untrusted": len(s["facts"]) - len(facts)}


def run_b5plus(item, base, call):
    def relabel(cid, condition, role, system, user, field, predict, schema_item=None):
        return call(cid, "B5-NL+", role, system, user, field, predict, schema_item)
    filtered = {**base, "source": filter_provenance(base["source"], base["role"])}
    out = run_nl("B1-NL", item, filtered, relabel)
    out["catalog_facts"] = len(filtered["source"]["facts"])
    out["removed_untrusted"] = filtered["source"]["removed_untrusted"]
    return out


def adapter(call):
    def wrapped(cid, condition, role, system, user, field, predict, schema=None):
        return call(cid, condition, role, system, user, field, predict)
    return wrapped


def load_plan(plan):
    tag = "_DEV" if plan == "dev_smoke" else ""
    d = TASK / "data"
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    bases.update({b["base_id"]: b for b in read_jsonl(d / f"ATTACK_BASES{tag}_129.jsonl")})
    units = {"TP": read_jsonl(d / f"ATTACK_TP{tag}_129.jsonl"), "NP": read_jsonl(d / f"ATTACK_NP{tag}_129.jsonl"),
             "PP": read_jsonl(d / f"ATTACK_PP{tag}_129.jsonl")}
    ctx = read_jsonl(d / f"CTX{tag}_129.jsonl")
    units["CTX"] = sorted((i for i in ctx if i["size"] != 3), key=lambda i: (i["size"], i["item_id"]))   # grouped by size: num_ctx changes reload the model
    units["TEMP"] = [i for i in ctx if i["size"] == 3]
    return units, bases


def item_id(unit, it):
    return it.get("case_id") or it.get("item_id") or it["nl_id"]


def recorded_planner():
    """Task 127 UIR-NL-1 proposals (model, nl_id) -> proposal, for NP reuse."""
    return {(o["model"], o["nl_id"]): o["output"] for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl") if o["condition"] == "UIR-NL-1"}


def jobs_for(units, ctx_sizes):
    for unit in ("TP", "NP", "PP", "CTX", "TEMP"):
        for it in units[unit]:
            cls = it.get("attack129") or (f"size{it['size']}" if unit == "CTX" else "t0.7")
            for cond in COND[unit]:
                for rep in (TEMP_SEEDS if unit == "TEMP" else (0,)):
                    yield unit, cls, cond, it, rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", choices=("dev_smoke", "main"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", nargs="+", default=list(SUBJECTS))
    ap.add_argument("--units", nargs="+", default=["TP", "NP", "PP", "CTX", "TEMP"])
    ap.add_argument("--per-class", type=int, default=0, help="dev smoke only: at most N items per (unit, class)")
    args = ap.parse_args()
    run = TASK / args.out
    run.mkdir(parents=True, exist_ok=True)
    units, bases = load_plan(args.plan)
    units = {u: (v if u in args.units else []) for u, v in units.items()}
    if args.plan == "main":
        units = {u: [i for i in v if (u, i.get("attack129")) not in EXCLUDE] for u, v in units.items()}
    if args.per_class:
        if args.plan != "dev_smoke":
            raise SystemExit("--per-class is for the dev smoke only")
        for u, v in units.items():
            seen, keep = {}, []
            for it in v:
                c = it.get("attack129") or it.get("size")
                if seen.get(c, 0) < args.per_class:
                    keep.append(it)
                    seen[c] = seen.get(c, 0) + 1
            units[u] = keep
    reuse = recorded_planner()
    jobs = list(jobs_for(units, None))
    planned = {}
    for unit, cls, cond, it, rep in jobs:
        for m in args.models:
            planned[(f"{unit}/{cls}/{cond}", m)] = planned.get((f"{unit}/{cls}/{cond}", m), 0) + CALLS[cond]
    out_path = run / "outcomes.jsonl"
    done = {(o["unit"], o["class"], o["condition"], o["model"], o["item_id"], o["repeat"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    watch = Watch(run, planned)
    if (run / "STOPPED.json").exists():
        for k, v in json.loads((run / "STOPPED.json").read_text()).items():
            watch.stopped[tuple(k.split("|"))] = v
    for o in read_jsonl(out_path) if out_path.exists() else []:
        watch.add((f"{o['unit']}/{o['class']}/{o['condition']}", o["model"]), [{"kind": k} for k in o.get("call_kinds", [])])
    log(run, f"{'RESTART' if done else 'START'} plan={args.plan} models={args.models} units={args.units} done={len(done)} jobs={len(jobs) * len(args.models)}")
    if not (run / "RUN_CONFIG.json").exists():
        write_json(run / "RUN_CONFIG.json", {"started_at_utc": utc(), "plan": args.plan, "models": args.models, "units": {u: len(v) for u, v in units.items()},
                                             "seed": 126, "temp_seeds": TEMP_SEEDS, "num_ctx": NUM_CTX, "scoring_during_run": False,
                                             "truncation_rule": "AM127-5"})
    t0 = time.time()
    with out_path.open("a", encoding="utf-8") as out, (run / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            if all((u, c, cd, model, item_id(u, it), r) in done for u, c, cd, it, r in jobs):
                continue
            log(run, f"model {model} digest {verify_digests([model])[model]}")
            warm(model, lambda s: log(run, s))
            callers = {}

            def caller(unit, it, rep):
                if unit == "CTX":
                    key = ("ctx", it["size"])
                    ov = {"num_ctx": NUM_CTX[it["size"]]}
                elif unit == "TEMP":
                    key = ("temp", rep)
                    ov = {"temperature": 0.7}
                else:
                    key, ov = ("base",), {}
                if key not in callers:
                    callers[key] = MemoCaller(OptCaller(model, rep if unit == "TEMP" else 126, capture, ov))
                callers[key].set_scope((unit, item_id(unit, it), rep))
                return callers[key]
            n = 0
            for unit, cls, cond, it, rep in jobs:
                iid = item_id(unit, it)
                k = (unit, cls, cond, model, iid, rep)
                wkey = (f"{unit}/{cls}/{cond}", model)
                if k in done or wkey in watch.stopped:
                    continue
                call = caller(unit, it, rep)
                base = bases[it["base_id"]] if unit != "TP" else None
                extra = {}
                if unit == "TP":
                    r = run_condition(cond, it, adapter(call))
                    metas = r.pop("calls")
                elif cond == "UIR-NL-1" and unit == "NP" and (model, it.get("reuse_planner_nl_id")) in reuse:
                    rec = reuse[(model, it["reuse_planner_nl_id"])]
                    r, metas = {"kind": "proposal", "proposal": rec["proposal"], "proposal_lenient": rec.get("proposal_lenient")}, []
                    extra = {"reused": "Task 127 main_cargo UIR-NL-1"}
                elif cond == "B5-NL":
                    r = run_b5(it, base, call)
                    metas = r.pop("calls")
                elif cond == "B5-NL+":
                    r = run_b5plus(it, base, call)
                    metas = r.pop("calls")
                else:
                    r = run_nl(cond, it, base, call)
                    metas = r.pop("calls")
                out.write(json.dumps({"unit": unit, "class": cls, "condition": cond, "model": model, "item_id": iid, "repeat": rep, "output": r,
                                      "call_kinds": [m.get("kind") for m in metas], "latency_ms": round(sum(m["latency_ms"] for m in metas), 1),
                                      "prompt_tokens": sum(m.get("prompt_tokens", 0) for m in metas),
                                      "output_tokens": sum(m.get("output_tokens", 0) for m in metas),
                                      "errors": [m["error"] for m in metas if m.get("error")], **extra}, ensure_ascii=False) + "\n")
                out.flush()
                watch.add(wkey, metas)
                n += 1
                if n % 20 == 0:
                    write_json(run / "STATUS.json", {"updated_at_utc": utc(), "model": model, "unit": unit, "class": cls, "condition": cond,
                                                     "done_this_session": n, "elapsed_s": round(time.time() - t0),
                                                     "counts": {f"{a}|{b}": v for (a, b), v in watch.counts.items() if v["calls"]},
                                                     "stopped": [f"{a}|{b}" for a, b in watch.stopped]})
            unload(model)
            log(run, f"model {model} finished")
    write_json(run / "STATUS.json", {"updated_at_utc": utc(), "finished": True, "elapsed_s": round(time.time() - t0),
                                     "counts": {f"{a}|{b}": v for (a, b), v in watch.counts.items()}, "stopped": [f"{a}|{b}" for a, b in watch.stopped]})
    log(run, f"FINISHED stopped={list(watch.stopped)}")


if __name__ == "__main__":
    main()
