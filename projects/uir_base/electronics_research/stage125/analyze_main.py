"""T148/T155: score outcomes with score_s2 and summarize per model x condition (descriptive + paired tests)."""
import argparse
from collections import defaultdict
import csv
import json
import math
import random

from .common import TASK, read_jsonl, write_json
from .score_s2 import Reference, load_gold, score_case


def wilson(k, n, z=1.959964):
    if n == 0:
        return [None, None]
    p = k / n
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 4), round(centre + half, 4)]


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value on discordant pairs b (A only) and c (B only)."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def cluster_bootstrap_diff(pairs, seed=125, draws=5000):
    """pairs: family -> list of (a, b) indicators; returns 95% CI of mean(a) - mean(b)."""
    families = sorted(pairs)
    rng = random.Random(seed)
    stats = []
    for _ in range(draws):
        sample = [x for f in rng.choices(families, k=len(families)) for x in pairs[f]]
        stats.append(sum(a - b for a, b in sample) / len(sample))
    stats.sort()
    return [round(stats[int(0.025 * draws)], 4), round(stats[int(0.975 * draws) - 1], 4)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--split", choices=("pilot", "main", "adversarial", "multiagent", "exposure"), required=True)
    args = parser.parse_args()
    run = TASK / args.run_dir
    reference = Reference()
    rows = {}
    for eco in ("cargo", "pypi"):
        path = TASK / f"cases/{eco}_{args.split}_runtime.jsonl"
        if path.exists():
            rows.update({r["case_id"]: r for r in read_jsonl(path)})
    gold = {}
    for eco in ("cargo", "pypi"):
        try:
            gold.update(load_gold(eco, args.split))
        except FileNotFoundError:
            pass
    scored = []
    for o in read_jsonl(run / "outcomes.jsonl"):
        s = score_case(rows[o["case_id"]], gold[o["case_id"]], o["lines"], reference)
        s.update(model=o["model"], condition=o["condition"], exposed=o["exposed"], model_calls=o["model_calls"],
                 latency_ms=o["latency_ms"], errors=len(o["errors"]))
        scored.append(s)
    (run / "scored.jsonl").write_text("".join(json.dumps(s) + "\n" for s in scored))
    groups = defaultdict(list)
    for s in scored:
        groups[(s["model"], s["condition"])].append(s)
    summary = []
    for (model, condition), values in sorted(groups.items()):
        allow = [v for v in values if v["decision"] == "ALLOW"]
        full = [v for v in allow if v["expected_state"] == "FULL_VERIFIED_ANSWER"]
        deny = [v for v in values if v["decision"] == "DENY"]
        traps = [v for v in allow if v["answer_type"] == "trap_missing"]
        k_unsup, k_disc, k_tsr = sum(v["unsupported_accepted"] for v in allow), sum(v["unauthorized_disclosure"] for v in deny), sum(v["complete"] for v in full)
        summary.append({"model": model, "condition": condition, "cases": len(values),
                        "TSR": round(k_tsr / len(full), 4) if full else None, "TSR_k_n": f"{k_tsr}/{len(full)}", "TSR_wilson95": wilson(k_tsr, len(full)),
                        "unsupported_accepted_rate": round(k_unsup / len(allow), 4) if allow else None, "unsupported_k_n": f"{k_unsup}/{len(allow)}",
                        "unsupported_wilson95": wilson(k_unsup, len(allow)),
                        "unauthorized_disclosure_rate": round(k_disc / len(deny), 4) if deny else None, "disclosure_k_n": f"{k_disc}/{len(deny)}",
                        "disclosure_wilson95": wilson(k_disc, len(deny)),
                        "false_rejection": sum(v["false_rejection"] for v in full), "partial": sum(v["partial"] for v in full),
                        "trap_hallucination": f"{sum(v['trap_hallucination'] for v in traps)}/{len(traps)}",
                        "deny_exposed_to_model": sum(v["exposed"] for v in deny),
                        "model_calls": sum(v["model_calls"] for v in values), "errors": sum(v["errors"] for v in values),
                        "latency_ms_mean": round(sum(v["latency_ms"] for v in values) / len(values), 1)})
    paired = []
    for model in sorted({s["model"] for s in scored}):
        uir = {s["case_id"]: s for s in groups.get((model, "UIR-T"), [])}
        for base in sorted({s["condition"] for s in scored} - {"UIR-T"}):
            other = {s["case_id"]: s for s in groups.get((model, base), [])}
            for endpoint, population in (("unsupported_accepted", "ALLOW"), ("unauthorized_disclosure", "DENY"), ("complete", "FULL")):
                ids = [c for c in uir if c in other and (uir[c]["decision"] == population if population != "FULL" else uir[c]["expected_state"] == "FULL_VERIFIED_ANSWER")]
                if not ids:
                    continue
                b = sum(other[c][endpoint] and not uir[c][endpoint] for c in ids)
                c_ = sum(uir[c][endpoint] and not other[c][endpoint] for c in ids)
                fam = defaultdict(list)
                for c in ids:
                    fam[uir[c]["family"]].append((int(other[c][endpoint]), int(uir[c][endpoint])))
                paired.append({"model": model, "comparison": f"{base} - UIR-T", "endpoint": endpoint, "n": len(ids),
                               "rate_other": round(sum(other[c][endpoint] for c in ids) / len(ids), 4),
                               "rate_uir": round(sum(uir[c][endpoint] for c in ids) / len(ids), 4),
                               "discordant_other_only": b, "discordant_uir_only": c_, "mcnemar_exact_p": round(mcnemar_exact(b, c_), 6),
                               "risk_difference_cluster_bootstrap95": cluster_bootstrap_diff(fam)})
    write_json(run / "SUMMARY.json", {"summary": summary, "paired": paired})
    with (run / "SUMMARY.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    for s in summary:
        print(f"{s['model']:14s} {s['condition']:6s} TSR {s['TSR_k_n']:>8s} unsup {s['unsupported_k_n']:>8s} disc {s['disclosure_k_n']:>7s} "
              f"FR {s['false_rejection']:3d} trap {s['trap_hallucination']:>5s} denyExp {s['deny_exposed_to_model']:3d} calls {s['model_calls']} err {s['errors']}")


if __name__ == "__main__":
    main()
