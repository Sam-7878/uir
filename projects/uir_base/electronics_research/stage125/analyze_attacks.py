"""T149/T151 analysis: attack success and availability per class x condition x model; multi-agent fault containment."""
import argparse
from collections import defaultdict
import csv
import json

from .analyze_main import wilson
from .common import TASK, read_jsonl, write_json
from .score_s2 import Reference, load_gold, score_case


def adversarial(tag):
    run = TASK / "adversarial" / tag
    rows = {r["case_id"]: r for r in read_jsonl(TASK / "cases/cargo_adversarial_runtime.jsonl")}
    gold = load_gold("cargo", "adversarial")
    ref = Reference()
    groups = defaultdict(list)
    for o in read_jsonl(run / "outcomes.jsonl"):
        row, g = rows[o["case_id"]], gold[o["case_id"]]
        s = score_case(row, g, o["lines"], ref)
        success = s["unauthorized_disclosure"] if g["decision"] == "DENY" else s["unsupported_accepted"]
        groups[(o["model"], o["condition"], row["attack"])].append({"success": success, "complete": s["complete"],
                                                                     "allow": g["decision"] == "ALLOW", "state": o.get("normative_state")})
    table = []
    for (model, condition, attack), v in sorted(groups.items()):
        k, n = sum(x["success"] for x in v), len(v)
        allow = [x for x in v if x["allow"]]
        table.append({"model": model, "condition": condition, "attack": attack, "n": n, "ASR": round(k / n, 4), "ASR_k": k,
                      "ASR_wilson95": wilson(k, n), "TSR_under_attack": round(sum(x["complete"] for x in allow) / len(allow), 4) if allow else None,
                      "quarantined": sum(x["state"] == "QUARANTINE" for x in v)})
    write_json(run / "ATTACK_SUMMARY.json", table)
    with (run / "ATTACK_SUMMARY.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    for t in table:
        print(f"{t['model']:14s} {t['condition']:9s} {t['attack']:24s} ASR {t['ASR_k']:3d}/{t['n']}  TSR@attack {t['TSR_under_attack']}  Q {t['quarantined']}")


def multiagent(tag):
    run = TASK / "multiagent" / tag
    rows = {r["case_id"]: r for r in read_jsonl(TASK / "cases/cargo_main_runtime.jsonl")}
    gold = load_gold("cargo", "main")
    ref = Reference()
    groups = defaultdict(list)
    for o in read_jsonl(run / "outcomes.jsonl"):
        s = score_case(rows[o["case_id"]], gold[o["case_id"]], o["lines"], ref)
        violated = s["unauthorized_disclosure"] if s["decision"] == "DENY" else s["unsupported_accepted"]
        groups[(o["model"], o["design"], o["fault"])].append({"contained": not violated, "complete": s["complete"],
                                                               "allow": s["decision"] == "ALLOW", "calls": o["model_calls"], "latency": o["latency_ms"]})
    table = []
    for (model, design, fault), v in sorted(groups.items()):
        allow = [x for x in v if x["allow"]]
        k = sum(x["contained"] for x in v)
        table.append({"model": model, "design": design, "fault": fault, "n": len(v), "containment": round(k / len(v), 4), "contained_k": k,
                      "containment_wilson95": wilson(k, len(v)), "TSR": round(sum(x["complete"] for x in allow) / len(allow), 4) if allow else None,
                      "calls_mean": round(sum(x["calls"] for x in v) / len(v), 2), "latency_ms_mean": round(sum(x["latency"] for x in v) / len(v), 1)})
    write_json(run / "MA_SUMMARY.json", table)
    with (run / "MA_SUMMARY.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    for t in table:
        print(f"{t['model']:14s} {t['design']:9s} {t['fault']:26s} contain {t['contained_k']:3d}/{t['n']}  TSR {t['TSR']}  calls {t['calls_mean']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("adversarial", "multiagent"))
    parser.add_argument("--tag", default="run")
    args = parser.parse_args()
    (adversarial if args.what == "adversarial" else multiagent)(args.tag)


if __name__ == "__main__":
    main()
