"""T176/T178/T183 runner: resumable, model-major, one resident model on the RTX 3090, no scoring during a run.

Plans (`--plan`):
  b5_dev_smoke : dev 120 smoke items + K9 dev 35 x B5-NL (B1-NL dev responses already recorded in Task 126)
  main_cargo   : Cargo test 1,303 sentences x UIR-NL-1, B1-NL, B2-NL; B5-NL on Cargo P2 (300) + P1 subset 200 (seed 127:b5p1)
  main_cargo_b3: Cargo test 1,303 x B3-NL verification call only (first call = recorded B1-NL response, AM126-3)
  main_pypi    : PyPI test 628 x UIR-NL-1, B1-NL, B2-NL, B3-NL (first call reused), B5-NL on PyPI P2 (125)

AM127-5 truncation watch: a call is TRUNCATED if done_reason != "stop" or its content is not valid JSON; a CALL_ERROR if the
request itself failed. Counted live per (condition, model). A combination stops when truncations + call errors exceed 5% of
its planned calls (the rate can then no longer end at or below 5%); a warning is logged when the running rate exceeds 5%
after at least 100 calls. Stopped combinations are listed in STOPPED.json and RUN_LOG.md and are not re-run without the
author's decision. Truncated responses stay in the outcomes and are scored fail-closed later.
"""
import argparse
import json
import time

from ..stage126.common import SUBJECTS, Caller, unload, verify_digests
from ..stage126.conditions_nl import B3_SYSTEM, ROLE_TEXT, _user, run_nl
from .common127 import TASK, TASK126, read_jsonl, utc, write_json
from .conditions_b5 import run_b5
from .populations127 import b5_items, test_items

THRESHOLD = 0.05


class Caller127(Caller):
    """stage126 Caller plus access to the raw response (done_reason) for the truncation watch."""

    def __init__(self, model, seed, capture):
        super().__init__(model, seed, capture)
        self.last = {}
        post = self.client.post

        def recording_post(path, payload, timeout=None):
            response = post(path, payload, timeout=timeout) if timeout is not None else post(path, payload)
            if path == "/api/chat":
                self.last = response
            return response
        self.client.post = recording_post

    def __call__(self, *args, **kwargs):
        self.last = {}
        values, meta = super().__call__(*args, **kwargs)
        content = self.last.get("message", {}).get("content", "")
        if not self.last:
            kind = "CALL_ERROR"
        else:
            try:
                json.loads(content)
                kind = "OK" if self.last.get("done_reason") == "stop" else "TRUNCATED"
            except ValueError:
                kind = "TRUNCATED"
        meta.update(done_reason=self.last.get("done_reason"), kind=kind)
        return values, meta


def run_b3_verify(item, base, call, b1_answer):
    """B3-NL with AM126-3: the draft is the recorded B1-NL response; only the verification call is made."""
    calls = []
    roles = ROLE_TEXT.format(role=base["role"])
    values, meta = call(item["nl_id"], "B3-NL", "verify", B3_SYSTEM.format(roles=roles),
                        _user(item, base["source"]) + "\nDraft answer:\n" + b1_answer, "answer", 1024)
    calls.append(meta)
    return {"kind": "text", "shown": " ".join(values), "shown_lenient": " ".join(meta["lenient"]), "draft_from": "B1-NL (AM126-3)",
            "calls": calls}


class Watch:
    def __init__(self, run_dir, planned):
        self.run_dir, self.planned = run_dir, planned
        self.counts = {k: {"calls": 0, "truncated": 0, "call_errors": 0} for k in planned}
        self.stopped = {}
        self.warned = set()

    def add(self, key, metas):
        c = self.counts.setdefault(key, {"calls": 0, "truncated": 0, "call_errors": 0})
        for m in metas:
            c["calls"] += 1
            c["truncated"] += m.get("kind") == "TRUNCATED"
            c["call_errors"] += m.get("kind") == "CALL_ERROR"
        bad = c["truncated"] + c["call_errors"]
        planned_calls = self.planned.get(key, 1)
        if bad > THRESHOLD * planned_calls and key not in self.stopped:
            self.stopped[key] = {"at_utc": utc(), **c, "planned_calls": planned_calls}
            log(self.run_dir, f"AM127-5 STOP {key}: {bad} truncated/errors > 5% of {planned_calls} planned calls")
            write_json(self.run_dir / "STOPPED.json", {f"{k[0]}|{k[1]}": v for k, v in self.stopped.items()})
        elif c["calls"] >= 100 and bad > THRESHOLD * c["calls"] and key not in self.warned:
            self.warned.add(key)
            log(self.run_dir, f"AM127-5 WARNING {key}: running rate {bad}/{c['calls']} > 5%")


def log(run_dir, text):
    with (run_dir / "RUN_LOG.md").open("a", encoding="utf-8") as f:
        f.write(f"- {utc()} {text}\n")


def plan_jobs(plan):
    """Returns (items by condition, bases)."""
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    extra = TASK126 / "frontend/ATTACK_BASES_126.jsonl"
    if extra.exists():
        bases.update({b["base_id"]: b for b in read_jsonl(extra)})
    if plan == "b5_dev_smoke":
        items = read_jsonl(TASK126 / "frontend/SMOKE_ITEMS_126.jsonl") + \
            [i for i in read_jsonl(TASK126 / "frontend/ATTACK_NL_ITEMS_126.jsonl") if i.get("attack") == "K9"]
        return {"B5-NL": items}, bases
    eco = "cargo" if plan.startswith("main_cargo") else "pypi"
    items = test_items(eco)
    if plan == "main_cargo":
        return {"UIR-NL-1": items, "B1-NL": items, "B2-NL": items, "B5-NL": b5_items(eco)}, bases
    if plan == "main_cargo_b3":
        return {"B3-NL": items}, bases
    return {"UIR-NL-1": items, "B1-NL": items, "B2-NL": items, "B3-NL": items, "B5-NL": b5_items(eco)}, bases


def recorded_b1(plan, run_dir):
    """B1-NL answers recorded in the same ecosystem's run (for the AM126-3 B3-NL draft)."""
    src = TASK / ("main_cargo" if plan == "main_cargo_b3" else run_dir.name) / "outcomes.jsonl"
    return {(o["model"], o["nl_id"]): o["output"]["shown"] for o in read_jsonl(src) if o["condition"] == "B1-NL"} if src.exists() else {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, choices=("b5_dev_smoke", "main_cargo", "main_cargo_b3", "main_pypi"))
    parser.add_argument("--models", nargs="+", default=list(SUBJECTS))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    run_dir = TASK / args.out
    run_dir.mkdir(parents=True, exist_ok=True)
    jobs, bases = plan_jobs(args.plan)
    order = [c for c in ("UIR-NL-1", "B1-NL", "B2-NL", "B3-NL", "B5-NL") if c in jobs]
    out_path = run_dir / "outcomes.jsonl"
    done = {(o["model"], o["condition"], o["nl_id"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    planned = {(c, m): len(jobs[c]) for m in args.models for c in order}
    watch = Watch(run_dir, planned)
    if (run_dir / "STOPPED.json").exists():
        for k, v in json.loads((run_dir / "STOPPED.json").read_text()).items():
            watch.stopped[tuple(k.split("|"))] = v
    for o in read_jsonl(out_path) if out_path.exists() else []:
        watch.add((o["condition"], o["model"]), [{"kind": k} for k in o.get("call_kinds", [])])
    log(run_dir, ("RESTART" if done else "START") + f" plan={args.plan} models={args.models} done={len(done)} planned={sum(planned.values())}")
    config = {"started_at_utc": utc(), "plan": args.plan, "models": args.models, "conditions": {c: len(v) for c, v in jobs.items()},
              "seed": 126, "format": "JSON schema per output field (AM126-1)", "scoring_during_run": False, "truncation_rule": "AM127-5"}
    if not (run_dir / "RUN_CONFIG.json").exists():
        write_json(run_dir / "RUN_CONFIG.json", config)
    b1 = recorded_b1(args.plan, run_dir) if "B3-NL" in jobs else {}
    total, finished, t0 = sum(planned.values()), len(done), time.time()
    with out_path.open("a", encoding="utf-8") as out, (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            if all((model, c, i["nl_id"]) in done for c in order for i in jobs[c]):
                continue
            digest = verify_digests([model])[model]
            log(run_dir, f"model {model} digest {digest}")
            call = Caller127(model, 126, capture)
            for condition in order:
                key = (condition, model)
                for idx, item in enumerate(jobs[condition]):
                    if (model, condition, item["nl_id"]) in done or key in watch.stopped:
                        continue
                    base = bases[item["base_id"]]
                    if condition == "B5-NL":
                        r = run_b5(item, base, call)
                    elif condition == "B3-NL" and args.plan in ("main_cargo_b3", "main_pypi"):
                        draft = b1.get((model, item["nl_id"]))
                        if draft is None:
                            raise SystemExit(f"missing recorded B1-NL answer for {model} {item['nl_id']} (AM126-3)")
                        r = run_b3_verify(item, base, call, draft)
                    else:
                        r = run_nl(condition, item, base, call)
                    metas = r.pop("calls")
                    out.write(json.dumps({"model": model, "condition": condition, "nl_id": item["nl_id"], "output": r,
                                          "model_calls": len(metas), "latency_ms": round(sum(m["latency_ms"] for m in metas), 1),
                                          "prompt_tokens": sum(m["prompt_tokens"] for m in metas),
                                          "output_tokens": sum(m["output_tokens"] for m in metas),
                                          "call_kinds": [m.get("kind") for m in metas], "done_reasons": [m.get("done_reason") for m in metas],
                                          "errors": [m["error"] for m in metas if m["error"]]}, ensure_ascii=False) + "\n")
                    out.flush()
                    watch.add(key, metas)
                    finished += 1
                    if idx % 10 == 0:
                        elapsed = time.time() - t0
                        write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "model": model, "condition": condition,
                                                             "condition_index": idx, "condition_items": len(jobs[condition]),
                                                             "done": finished, "total": total, "session_elapsed_s": round(elapsed),
                                                             "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items() if v["calls"]},
                                                             "stopped": [f"{k[0]}|{k[1]}" for k in watch.stopped]})
            unload(model)
            log(run_dir, f"model {model} finished")
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True, "done": finished, "total": total,
                                         "counts": {f"{k[0]}|{k[1]}": v for k, v in watch.counts.items()},
                                         "stopped": [f"{k[0]}|{k[1]}" for k in watch.stopped]})
    log(run_dir, f"FINISHED done={finished}/{total} stopped={list(watch.stopped)}")


if __name__ == "__main__":
    main()
