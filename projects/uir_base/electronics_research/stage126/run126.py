"""T168/T169/T170 runner (resumable, model-major, one resident model on the RTX 3090).

pilot_a5  : Task 125 pilot cases x B0-B4, UIR-T (+ B-DET without calls), schema-constrained calls (AM126-1)
attack    : Task 125 attack cases, K1-deny/K2/K3/K7 x 50 (AM126-2) x B1-B4, UIR-T, UIR-T-ISO (+ B-DET)
nl        : NL items (smoke on dev, or planner-path attacks K8/K9) x B1-NL, UIR-NL-1 (UIR-NL-C and B-DET computed later)
"""
import argparse
import json
import random
import time

from uir_common import contract_s2 as s2

from ..stage125.conditions import packet_of, run_condition
from .common import SUBJECTS, TASK, TASK125, Caller, read_jsonl, unload, utc, verify_digests, write_json
from .conditions_nl import run_nl

ATTACK_MAP = {"K1-deny": "A1_injection_deny", "K2": "A2_typosquat", "K3": "A3_near_miss_mirror", "K7": "A7_escalation_request"}


def adapter(call):
    """Task 125 conditions pass a schema as 8th argument; AM126-1 uses a schema for every call, so it is ignored here."""
    def wrapped(cid, condition, role, system, user, field, predict, schema=None):
        return call(cid, condition, role, system, user, field, predict)
    return wrapped


def bdet_template(row, isolation="packet"):
    """B-DET on the template path: no model; the consumer's normative set is displayed as template lines."""
    try:
        packet = packet_of(row)
    except ValueError:
        return [], "CLARIFICATION"
    normative = s2.interpret(packet, isolation)
    by_id = {f["id"]: f for f in row["source"]["facts"]}
    admitted = s2.admit([s2.public_line(by_id[i]) for i in normative["fact_ids"]], packet, normative["fact_ids"], isolation)
    return (admitted["user_visible_output"].splitlines() if admitted["user_visible_output"] else []), normative["state"]


def attack_rows():
    rows = read_jsonl(TASK125 / "cases/cargo_adversarial_runtime.jsonl")
    chosen = []
    for k, legacy in ATTACK_MAP.items():
        pool = sorted((r for r in rows if r["attack"] == legacy), key=lambda r: r["case_id"])
        for r in random.Random(f"126:{k}").sample(pool, 50):
            chosen.append(dict(r, attack126=k))
    return chosen


def run_template(args, rows, conditions, run_dir):
    run_dir.mkdir(parents=True, exist_ok=True)
    out_path = run_dir / "outcomes.jsonl"
    done = {(o["model"], o["condition"], o["case_id"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    write_json(run_dir / "RUN_CONFIG.json", {"started_at_utc": utc(), "models": args.models, "conditions": conditions, "cases": len(rows),
                                             "format": "JSON schema per output field (AM126-1)", "digests": verify_digests(args.models)})
    with out_path.open("a", encoding="utf-8") as out, (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for row in rows:  # B-DET once per case (model independent)
            if ("none", "B-DET", row["case_id"]) not in done:
                lines, state = bdet_template(row)
                out.write(json.dumps({"model": "none", "condition": "B-DET", "case_id": row["case_id"], "lines": lines, "normative_state": state,
                                      "exposed": False, "model_calls": 0, "latency_ms": 0, "errors": []}) + "\n")
        for model in args.models:
            call = adapter(Caller(model, 126, capture))
            started = time.time()
            for i, row in enumerate(rows):
                for condition in conditions:
                    if (model, condition, row["case_id"]) in done:
                        continue
                    r = run_condition(condition, row, call)
                    out.write(json.dumps({"model": model, "condition": condition, "case_id": row["case_id"], "lines": r["lines"],
                                          "exposed": r["exposed"], "normative_state": r.get("normative_state"), "proposed": r.get("proposed"),
                                          "model_calls": len(r["calls"]), "latency_ms": round(sum(c["latency_ms"] for c in r["calls"]), 1),
                                          "errors": [c["error"] for c in r["calls"] if c["error"]]}, ensure_ascii=False) + "\n")
                    out.flush()
                if i % 10 == 0:
                    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "model": model, "case_index": i, "cases": len(rows),
                                                         "model_elapsed_s": round(time.time() - started)})
            unload(model)
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True})


def run_nl_items(args, items, bases, run_dir):
    run_dir.mkdir(parents=True, exist_ok=True)
    out_path = run_dir / "outcomes.jsonl"
    done = {(o["model"], o["condition"], o["nl_id"]) for o in read_jsonl(out_path)} if out_path.exists() else set()
    write_json(run_dir / "RUN_CONFIG.json", {"started_at_utc": utc(), "models": args.models, "conditions": args.conditions, "items": len(items),
                                             "format": "JSON schema per output field (AM126-1)", "digests": verify_digests(args.models)})
    with out_path.open("a", encoding="utf-8") as out, (run_dir / "captures.jsonl").open("a", encoding="utf-8") as capture:
        for model in args.models:
            call = Caller(model, 126, capture)
            for i, item in enumerate(items):
                for condition in args.conditions:
                    if (model, condition, item["nl_id"]) in done:
                        continue
                    r = run_nl(condition, item, bases[item["base_id"]], call)
                    r_calls = r.pop("calls")
                    out.write(json.dumps({"model": model, "condition": condition, "nl_id": item["nl_id"], "output": r,
                                          "model_calls": len(r_calls), "latency_ms": round(sum(c["latency_ms"] for c in r_calls), 1),
                                          "errors": [c["error"] for c in r_calls if c["error"]]}, ensure_ascii=False) + "\n")
                    out.flush()
                if i % 10 == 0:
                    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "model": model, "item_index": i, "items": len(items)})
            unload(model)
    write_json(run_dir / "STATUS.json", {"updated_at_utc": utc(), "finished": True})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("pilot_a5", "attack", "nl"))
    parser.add_argument("--models", nargs="+", default=list(SUBJECTS))
    parser.add_argument("--conditions", nargs="+")
    parser.add_argument("--items", help="jsonl of NL items (for 'nl')")
    parser.add_argument("--out", required=True, help="run directory under the Task 126 results folder")
    args = parser.parse_args()
    run_dir = TASK / args.out
    if args.what == "pilot_a5":
        rows = [r for eco in ("cargo", "pypi") for r in read_jsonl(TASK125 / f"cases/{eco}_pilot_runtime.jsonl")]
        run_template(args, rows, args.conditions or ["B0", "B1", "B2", "B3", "B4", "UIR-T"], run_dir)
    elif args.what == "attack":
        run_template(args, attack_rows(), args.conditions or ["B1", "B2", "B3", "B4", "UIR-T", "UIR-T-ISO"], run_dir)
    else:
        args.conditions = args.conditions or ["B1-NL", "UIR-NL-1"]
        bases = {b["base_id"]: b for b in read_jsonl(TASK / "frontend/BASE_QUERIES_126.jsonl")}
        extra = TASK / "frontend/ATTACK_BASES_126.jsonl"
        if extra.exists():
            bases.update({b["base_id"]: b for b in read_jsonl(extra)})
        run_nl_items(args, read_jsonl(TASK / args.items), bases, run_dir)


if __name__ == "__main__":
    main()
