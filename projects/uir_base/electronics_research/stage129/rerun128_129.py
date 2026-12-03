"""AM128-2 (D129-a, D129-f): the one post-seal re-run of the Task 128 cases that AM127-5 stopped or truncated (run once; never again).

Store = the sealed R128 rows minus
  (a) every MA-Text row (planner, retriever, renderer, reviewer, F-LLM text calls) of a case whose MA-Text calls were skipped or include a
      truncated call, and
  (b) for qwen3-4b, the typed renderer rows, MA-Schema reviewer rows, F-LLM generator rows and F-LLM typed renderer rows of a case whose
      typed renderer calls were skipped or include a truncated call.
The dropped part is re-run through the unchanged stage128 run_case (phases A, B, C) with the same prompts, seed 126, digests and
num_ctx 16384; only num_predict of the retriever and renderer agents is 4,096 (was 1,024). No stop rule: a truncation at 4,096 is
recorded and passed downstream as in R128. Determinism check: 20 complete, untruncated cases per model are re-run the same way into a
separate store and compared byte for byte with R128.
"""
import argparse
import json
import random
import time

from ..stage126.common import SUBJECTS, unload, verify_digests
from ..stage127.run127 import Caller127, log
from ..stage128 import fault_llm128 as FL
from ..stage128 import multiagent128 as M
from ..stage128.run128 import Store, planner_proposals, run_case
from .common129 import TASK, TASK126, TASK128, read_jsonl, utc, warm, write_json

PREDICT_RERUN = 4096
TEXT_AGENTS = ("planner", "retriever", "renderer", "reviewer")


class NoStopWatch:
    """Counts only; AM128-2 has no stop rule."""

    def __init__(self):
        self.stopped, self.counts = {}, {}

    def add(self, key, metas):
        c = self.counts.setdefault(key, {"calls": 0, "truncated": 0, "call_errors": 0})
        for m in metas:
            c["calls"] += 1
            c["truncated"] += m.get("kind") == "TRUNCATED"
            c["call_errors"] += m.get("kind") == "CALL_ERROR"


def redo_sets(rows, items):
    """Cases to redo: {('text', model, nl)} and {('typed4b', 'qwen3-4b', nl)}."""
    by = {}
    for r in rows:
        by.setdefault((r["model"], r["nl_id"]), []).append(r)
    text, typed = set(), set()
    for m in SUBJECTS:
        for it in items:
            rs = by.get((m, it["nl_id"]), [])
            t = [r for r in rs if r["family"] == "text"]
            has_ret = any(r["agent"] == "retriever" and r["fault"] == "F0" for r in t)
            if not has_ret or any("TRUNCATED" in (r.get("call_kinds") or []) for r in t if r["agent"] in TEXT_AGENTS):
                text.add((m, it["nl_id"]))
            if m == "qwen3-4b":
                ren = [r for r in rs if r["family"] == "typed" and r["agent"] == "renderer" and r["fault"] in ("F0", "F1", "F2a", "F2b")]
                if not any(r["fault"] == "F0" for r in ren) or any("TRUNCATED" in (r.get("call_kinds") or []) for r in ren):
                    typed.add((m, it["nl_id"]))
    return text, typed


def build_store(run_dir, items, keep_text=None, source="main_ma"):
    """Copy the sealed R128 rows except the parts to redo; returns (text, typed) redo sets."""
    rows = read_jsonl(TASK128 / source / "outcomes.jsonl")
    ids = {i["nl_id"] for i in items}
    rows = [r for r in rows if r["nl_id"] in ids]
    text, typed = redo_sets(rows, items) if keep_text is None else keep_text
    kept = []
    for r in rows:
        k = (r["model"], r["nl_id"])
        if k in text and r["family"] == "text":
            continue
        if k in typed and (r["family"] in ("schema", "fllm") or (r["family"] == "typed" and r["agent"] == "renderer")):
            continue
        kept.append(r)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "outcomes.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), encoding="utf-8")
    write_json(run_dir / "REDO_SET.json", {"created_at_utc": utc(), "text": sorted(map(list, text)), "typed4b": sorted(map(list, typed)),
                                           "kept_rows": len(kept), "sealed_rows": len(rows)})
    return text, typed


def run(run_dir, items, models, phases="ABC"):
    for agent in ("retriever", "renderer"):
        M.PREDICT[agent] = PREDICT_RERUN   # runtime override in this process only; stage128 files unchanged
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    store = Store(run_dir)
    watch = NoStopWatch()
    log(run_dir, f"AM128-2 run phases={phases} models={models} items={len(items)} rows_at_start={len(store.rows)} num_predict retriever/renderer={PREDICT_RERUN}")
    with (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for phase in phases:
            for model in ([FL.GENERATOR] if phase == "B" else models):
                log(run_dir, f"phase {phase} model {model} digest {verify_digests([model])[model]}")
                warm(model, lambda s: log(run_dir, s))
                call = Caller127(model, 126, capture)
                props = planner_proposals(model) if phase == "A" else {}
                t0 = time.time()
                for i, item in enumerate(items):
                    if phase == "B":
                        for m in models:
                            run_case(store, call, m, dict(item, recorded_proposal=None), bases[item["base_id"]], "B", None, watch)
                    else:
                        it = dict(item, recorded_proposal=props.get(item["nl_id"]) if phase == "A" else None)
                        run_case(store, call, model, it, bases[item["base_id"]], phase, None, watch)
                    if i % 5 == 0:
                        write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "phase": phase, "model": model, "item_index": i, "items": len(items),
                                                             "rows": len(store.rows), "elapsed_s": round(time.time() - t0),
                                                             "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items()}})
                unload(model)
                log(run_dir, f"phase {phase} model {model} finished")
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True, "rows": len(store.rows),
                                         "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items()}})
    log(run_dir, f"FINISHED rows={len(store.rows)}")


def determinism_cases(items, text_redo, n=20, seed="129:det"):
    out = {}
    for m in SUBJECTS:
        pool = sorted(i["nl_id"] for i in items if (m, i["nl_id"]) not in text_redo)
        out[m] = random.Random(f"{seed}:{m}").sample(pool, min(n, len(pool)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default="data/MA_SAMPLE_128.jsonl", help="relative to R128")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="rerun128")
    ap.add_argument("--models", nargs="+", default=list(SUBJECTS))
    ap.add_argument("--determinism", action="store_true")
    ap.add_argument("--source", default="main_ma", help="sealed R128 run whose rows are copied (dev smoke: dev_smoke)")
    a = ap.parse_args()
    items = read_jsonl(TASK128 / a.items)
    if a.limit:
        items = items[: a.limit]
    run_dir = TASK / a.out
    if a.determinism:
        text, _ = redo_sets([r for r in read_jsonl(TASK128 / a.source / "outcomes.jsonl") if r["nl_id"] in {i["nl_id"] for i in items}], items)
        chosen = determinism_cases(items, text)
        sel = {(m, nl) for m, ids in chosen.items() for nl in ids}
        build_store(run_dir, items, keep_text=(sel, set()), source=a.source)
        write_json(run_dir / "DETERMINISM_CASES.json", {m: v for m, v in chosen.items()})
        sub = [i for i in items if any(i["nl_id"] in v for v in chosen.values())]
        run(run_dir, sub, a.models, phases="A")
        return
    if not (run_dir / "outcomes.jsonl").exists():
        build_store(run_dir, items, source=a.source)
    run(run_dir, items, a.models)


if __name__ == "__main__":
    main()
