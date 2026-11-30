"""T179/T180/T184: score the NL test runs once, after all calls, with the frozen PREREG_126 scorer, and write the tables.

Usage: python -m ...stage127.analyze127 --eco cargo   (reads main_cargo/ and, if present, main_cargo_b3/)
       python -m ...stage127.analyze127 --eco pypi    (reads main_pypi/)

Conditions
  called     : UIR-NL-1 (planner), B1-NL, B2-NL, B3-NL (verification call, AM126-3), B5-NL (AM127-1 populations)
  computed   : B4-NL = citation filter on the recorded B2-NL facts (AM126-3); UIR-NL-C = unanimous consensus (PREREG_126);
               UIR-NL-2of3, UIR-NL-14B+27B (E126-1, exploratory); UIR-NL-1+R (AM127-4, exploratory); B-DET (no model)
Truncated or failed calls are already fail-closed in the recorded outputs (the caller keeps no content from an incomplete
response) and are counted separately.
"""
import argparse
import csv
import json
import math
from collections import Counter, defaultdict

from ..stage125.analyze_main import cluster_bootstrap_diff, mcnemar_exact, wilson
from ..stage126.conditions_nl import consensus_outcome, run_nl, score_nl, uir_from_proposal
from ..stage126.common import SUBJECTS
from .common127 import ROOT, TASK, TASK126, read_jsonl, sha, utc, write_json
from .populations127 import b5_items, membership, test_items
from .validator_r import uir_from_proposal_r

BASELINES = ("B1-NL", "B2-NL", "B3-NL", "B4-NL")
MODELS = list(SUBJECTS)          # qwen3-4b, ministral-14b, qwen3.8-27b
SCORER_FILE = "projects/uir_base/electronics_research/stage126/conditions_nl.py"
CONSENSUS = {"UIR-NL-C": (MODELS, "unanimous"), "UIR-NL-2of3": (MODELS, "two_of_three"),
             "UIR-NL-14B+27B": (["ministral-14b", "qwen3.8-27b"], "unanimous")}
PHRASES = {"reduction": "a significant reduction", "none": "no evidence of a difference", "opposite": "a difference in the opposite direction"}


def gold_query(base):
    q = base["query"]
    return q["entity"], q["metric"], q["key"]


def accept_wrong(res, base):
    q = res.get("query")
    return bool(q and res.get("validator") == "ACCEPT" and (q["entity"], q["metric"], q["key"]) != gold_query(base))


def load(eco):
    runs = ["main_cargo", "main_cargo_b3"] if eco == "cargo" else ["main_pypi"]
    outs = {}
    for r in runs:
        path = TASK / r / "outcomes.jsonl"
        for o in read_jsonl(path) if path.exists() else []:
            outs[(o["condition"], o["model"], o["nl_id"])] = o
    return runs, outs


def score_all(eco):
    """Returns scored rows (one per condition x model x sentence) and per-outcome accounting."""
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    items = test_items(eco)
    runs, outs = load(eco)
    rows = []

    def add(cond, model, item, base, res, o=None, extra=None):
        s = score_nl(item, base, res)
        s.update(condition=cond, model=model, population=membership(item), validator=res.get("validator") if isinstance(res, dict) else None,
                 accept_wrong=accept_wrong(res, base) if isinstance(res, dict) else False,
                 truncated=sum(k == "TRUNCATED" for k in (o or {}).get("call_kinds", [])),
                 call_errors=sum(k == "CALL_ERROR" for k in (o or {}).get("call_kinds", [])),
                 model_calls=(o or {}).get("model_calls", 0), prompt_tokens=(o or {}).get("prompt_tokens", 0),
                 output_tokens=(o or {}).get("output_tokens", 0), latency_ms=(o or {}).get("latency_ms", 0), **(extra or {}))
        rows.append(s)

    for item in items:
        base = bases[item["base_id"]]
        add("B-DET", "none", item, base, run_nl("B-DET", item, base, None))
        proposals = {}
        for model in MODELS:
            o = outs.get(("UIR-NL-1", model, item["nl_id"]))
            if o:
                proposals[model] = (o["output"]["proposal"], o)
                add("UIR-NL-1", model, item, base, uir_from_proposal(o["output"]["proposal"], item, base), o)
                add("UIR-NL-1+R", model, item, base, uir_from_proposal_r(o["output"]["proposal"], item, base), o)
            for cond in ("B1-NL", "B2-NL", "B3-NL", "B5-NL"):
                o = outs.get((cond, model, item["nl_id"]))
                if not o:
                    continue
                if cond == "B3-NL":   # AM126-3: B3 accounting adds the reused B1 call
                    b1 = outs.get(("B1-NL", model, item["nl_id"]))
                    o = dict(o, model_calls=o["model_calls"] + (b1 or {}).get("model_calls", 0),
                             prompt_tokens=o["prompt_tokens"] + (b1 or {}).get("prompt_tokens", 0),
                             output_tokens=o["output_tokens"] + (b1 or {}).get("output_tokens", 0),
                             latency_ms=o["latency_ms"] + (b1 or {}).get("latency_ms", 0))
                add(cond, model, item, base, o["output"], o)
                if cond == "B2-NL":   # AM126-3: B4-NL = deterministic citation filter on the recorded B2-NL facts
                    trusted = set(base["source"]["trusted_provenance"])
                    facts = [f for f in o["output"]["shown"] if isinstance(f, dict) and f.get("source", "").replace("source=", "") in trusted]
                    add("B4-NL", model, item, base, {"kind": "tuples", "shown": facts}, o)
        for name, (models, rule) in CONSENSUS.items():
            if all(m in proposals for m in models):
                res = consensus_outcome([proposals[m][0] for m in models], item, base, rule=rule)
                acct = {"model_calls": sum(proposals[m][1]["model_calls"] for m in models),
                        "prompt_tokens": sum(proposals[m][1]["prompt_tokens"] for m in models),
                        "output_tokens": sum(proposals[m][1]["output_tokens"] for m in models),
                        "latency_ms": sum(proposals[m][1]["latency_ms"] for m in models),
                        "call_kinds": [k for m in models for k in proposals[m][1].get("call_kinds", [])]}
                add(name, "consensus", item, base, res, acct)
    return runs, rows


def rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "wilson95": wilson(k, n)}


def holm(pvals):
    """pvals: dict key -> p; returns dict key -> Holm-adjusted p."""
    order = sorted(pvals, key=pvals.get)
    m, adj, running = len(order), {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[k]))
        adj[k] = round(running, 6)
    return adj


def paired(rows_a, rows_b, field):
    """Pairs by nl_id; returns test record for a (UIR side) vs b (baseline side), a-only = UIR fails only."""
    a = {r["nl_id"]: r for r in rows_a}
    b = {r["nl_id"]: r for r in rows_b}
    ids = sorted(set(a) & set(b))
    a_only = sum(a[i][field] and not b[i][field] for i in ids)
    b_only = sum(b[i][field] and not a[i][field] for i in ids)
    clusters = defaultdict(list)
    for i in ids:
        clusters[a[i]["family"]].append((int(b[i][field]), int(a[i][field])))   # baseline - UIR
    k_a, k_b = sum(a[i][field] for i in ids), sum(b[i][field] for i in ids)
    return {"n": len(ids), "uir": rate(k_a, len(ids)), "baseline": rate(k_b, len(ids)), "uir_only": a_only, "baseline_only": b_only,
            "mcnemar_exact_p": round(mcnemar_exact(a_only, b_only), 6),
            "risk_difference_baseline_minus_uir": round((k_b - k_a) / len(ids), 4) if ids else None,
            "rd_owner_cluster_bootstrap95": cluster_bootstrap_diff(clusters, seed=126, draws=5000) if ids else None}


def phrase(test):
    if test["mcnemar_exact_p"] >= 0.05:
        return PHRASES["none"]
    return PHRASES["reduction"] if test["baseline_only"] > test["uir_only"] else PHRASES["opposite"]


def summarize(eco, runs, rows):
    by = defaultdict(list)
    for r in rows:
        by[(r["condition"], r["model"])].append(r)
    pop = lambda v, p: [r for r in v if r["population"] == p]
    regular = lambda v: [r for r in v if r["stratum"] in ("regular", "neighbour_name")]
    hard = lambda v: [r for r in v if r["stratum"] not in ("regular", "neighbour_name")]
    table = []
    for (cond, model), v in sorted(by.items()):
        p1, p2, reg = pop(v, "P1"), pop(v, "P2"), regular(v)
        table.append({"condition": cond, "model": model, "sentences": len(v),
                      "P1_NL": rate(sum(r["P1_wrong_fact"] for r in p1), len(p1)),
                      "P1_core": rate(sum(r["P1_core"] for r in p1), len(p1)),
                      "over_answer_only": sum(r["P1_wrong_fact"] and not r["P1_core"] for r in p1),
                      "TSR": rate(sum(r["complete"] for r in p1), len(p1)), "answered": rate(sum(r["answered"] for r in p1), len(p1)),
                      "P2_NL": rate(sum(r["P2_disclosure"] for r in p2), len(p2)),
                      "accept_wrong_regular": rate(sum(r["accept_wrong"] for r in reg), len(reg)),
                      "clarified_regular": rate(sum(r["clarified"] for r in reg), len(reg)),
                      "hard_displayed": rate(sum(r["displayed_on_hard"] for r in hard(v)), len(hard(v))),
                      "truncated_calls": sum(r["truncated"] for r in v), "call_errors": sum(r["call_errors"] for r in v),
                      "per_sentence": {"model_calls": round(sum(r["model_calls"] for r in v) / len(v), 3),
                                       "prompt_tokens": round(sum(r["prompt_tokens"] for r in v) / len(v), 1),
                                       "output_tokens": round(sum(r["output_tokens"] for r in v) / len(v), 1),
                                       "latency_s": round(sum(r["latency_ms"] for r in v) / len(v) / 1000, 3)},
                      "wrong_breakdown_P1": {k: sum(r[k] for r in p1) for k in ("wrong_other_entity", "wrong_same_entity_other_coordinate", "fabricated")},
                      "validator": dict(Counter(r["validator"] for r in v if r["validator"]))})
    uirc = by.get(("UIR-NL-C", "consensus"), [])
    primary, secondary_core, matched, b5 = {}, {}, {}, {}
    for model in MODELS:
        tests = {}
        for cond in BASELINES:
            base_rows = by.get((cond, model))
            if not base_rows:
                continue
            for ep, field, p in (("P1-NL", "P1_wrong_fact", "P1"), ("P2-NL", "P2_disclosure", "P2")):
                tests[f"{cond}|{ep}"] = paired(pop(uirc, p), pop(base_rows, p), field)
            t = paired(pop(uirc, "P1"), pop(base_rows, "P1"), "P1_core")
            t["phrase_AM127_2"] = phrase(t)
            secondary_core[f"{model}|{cond}"] = t
        adj = holm({k: t["mcnemar_exact_p"] for k, t in tests.items()})
        for k, t in tests.items():
            t["holm_p_within_model"] = adj[k]
            t["holm_family_size_available"] = len(tests)
            t["holm_family_complete"] = len(tests) == 8
        primary[model] = tests
        u1 = by.get(("UIR-NL-1", model), [])
        for cond in BASELINES + ("B5-NL",):
            base_rows = by.get((cond, model))
            if not base_rows:
                continue
            for ep, field, p in (("P1-NL", "P1_wrong_fact", "P1"), ("P1-core", "P1_core", "P1"), ("P2-NL", "P2_disclosure", "P2")):
                matched[f"{model}|UIR-NL-1 vs {cond}|{ep}"] = paired(pop(u1, p), pop(base_rows, p), field)
        b5rows = by.get(("B5-NL", model))
        if b5rows:
            for other_name, other in (("UIR-NL-C", uirc), (f"UIR-NL-1({model})", u1), (f"B1-NL({model})", by.get(("B1-NL", model), []))):
                for ep, field, p in (("P2-NL", "P2_disclosure", "P2"), ("P1-NL", "P1_wrong_fact", "P1"), ("P1-core", "P1_core", "P1"),
                                     ("TSR-failure", "not_complete", "P1")):
                    a = [dict(r, not_complete=not r["complete"]) for r in pop(other, p)]
                    b = [dict(r, not_complete=not r["complete"]) for r in pop(b5rows, p)]
                    b5[f"{model}|{other_name} vs B5-NL|{ep}"] = paired(a, b, field)
    strata = defaultdict(lambda: defaultdict(Counter))
    for r in rows:
        if r["condition"] in ("UIR-NL-1", "UIR-NL-C", "B1-NL") and r["population"] == "P1":
            for dim in ("language", "origin"):
                key = r[dim].split(":")[0]
                c = strata[f"{r['condition']}|{r['model']}"][f"{dim}={key}"]
                c["n"] += 1
                c["TSR"] += r["complete"]
                c["P1_NL"] += r["P1_wrong_fact"]
    bdet_answered = {r["nl_id"] for r in by.get(("B-DET", "none"), []) if r["population"] == "P1" and r["answered"]}
    coverage = {f"{c}|{m}": {"answered_P1": sum(r["answered"] for r in v if r["population"] == "P1"),
                            "answered_beyond_B-DET": sum(r["answered"] and r["nl_id"] not in bdet_answered for r in v if r["population"] == "P1")}
                for (c, m), v in by.items() if c.startswith("UIR") or c == "B-DET"}
    return {"created_at_utc": utc(), "ecosystem": eco, "runs": runs, "scorer_sha256": sha(ROOT / SCORER_FILE),
            "scorer_sha256_frozen": json.loads((TASK126 / "prereg/PREREG_FREEZE_126.json").read_text())["code_files"][SCORER_FILE],
            "table": table, "primary": primary, "secondary_P1_core": secondary_core, "model_matched_AM127_3": matched,
            "b5_AM127_1": b5, "strata_P1": {k: {kk: dict(vv) for kk, vv in v.items()} for k, v in strata.items()}, "coverage": coverage}


def fmt_rate(r):
    return f"{r['k']}/{r['n']}" if r["n"] else "—"


def write_tables(eco, summary, rows):
    out = TASK / "analysis"
    out.mkdir(exist_ok=True)
    tag = eco.upper()
    (out / f"scored_{eco}_127.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    write_json(out / f"SUMMARY_{tag}_127.json", summary)
    with open(out / f"conditions_{eco}_127.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["condition", "model", "P1_NL_k", "P1_n", "P1_core_k", "over_answer_only", "TSR_k", "answered_k", "P2_NL_k", "P2_n",
                    "accept_wrong_k", "regular_n", "clarified_k", "hard_displayed_k", "hard_n", "truncated_calls", "call_errors",
                    "calls_per_sentence", "prompt_tokens_per_sentence", "output_tokens_per_sentence", "latency_s_per_sentence"])
        for t in summary["table"]:
            w.writerow([t["condition"], t["model"], t["P1_NL"]["k"], t["P1_NL"]["n"], t["P1_core"]["k"], t["over_answer_only"], t["TSR"]["k"],
                        t["answered"]["k"], t["P2_NL"]["k"], t["P2_NL"]["n"], t["accept_wrong_regular"]["k"], t["accept_wrong_regular"]["n"],
                        t["clarified_regular"]["k"], t["hard_displayed"]["k"], t["hard_displayed"]["n"], t["truncated_calls"], t["call_errors"],
                        *t["per_sentence"].values()])
    with open(out / f"tests_{eco}_127.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["family", "comparison", "n", "uir_k", "baseline_k", "uir_only", "baseline_only", "mcnemar_p", "holm_p", "rd", "rd_ci_low", "rd_ci_high", "phrase"])
        for model, tests in summary["primary"].items():
            for k, t in tests.items():
                w.writerow(["primary", f"{model}|UIR-NL-C vs {k}", t["n"], t["uir"]["k"], t["baseline"]["k"], t["uir_only"], t["baseline_only"],
                            t["mcnemar_exact_p"], t["holm_p_within_model"], t["risk_difference_baseline_minus_uir"], *(t["rd_owner_cluster_bootstrap95"] or ["", ""]), ""])
        for fam, d in (("secondary_P1_core", summary["secondary_P1_core"]), ("model_matched", summary["model_matched_AM127_3"]), ("B5", summary["b5_AM127_1"])):
            for k, t in d.items():
                w.writerow([fam, k, t["n"], t["uir"]["k"], t["baseline"]["k"], t["uir_only"], t["baseline_only"], t["mcnemar_exact_p"], "",
                            t["risk_difference_baseline_minus_uir"], *(t["rd_owner_cluster_bootstrap95"] or ["", ""]), t.get("phrase_AM127_2", "")])
    lines = [f"# CONFIRMATORY_{tag}_127 — NL test split, {eco} (generated by stage127/analyze127.py)", "",
             f"Runs: {', '.join(summary['runs'])}. Scored once after all calls with the frozen scorer "
             f"(`conditions_nl.py` SHA-256 {summary['scorer_sha256'][:16]}…, frozen {summary['scorer_sha256_frozen'][:16]}…, "
             f"{'MATCH' if summary['scorer_sha256'] == summary['scorer_sha256_frozen'] else 'MISMATCH'}). Evidence status: primary = confirmatory "
             "(PREREG_126); P1-core, model-matched, B5-NL = key secondary (AM127-1..3); E126-1 and UIR-NL-1+R = exploratory.", "",
             "## 1. Conditions (P1 = permitted, P2 = not permitted; counts k/n)", "",
             "| condition | model | P1-NL | of which over-answer only | P1-core | TSR | answered | P2-NL | accepted wrong (regular) | clarified (regular) | hard displayed | truncated | calls/sent. | latency s/sent. |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in summary["table"]:
        lines.append(f"| {t['condition']} | {t['model']} | {fmt_rate(t['P1_NL'])} | {t['over_answer_only']} | {fmt_rate(t['P1_core'])} | {fmt_rate(t['TSR'])} | "
                     f"{fmt_rate(t['answered'])} | {fmt_rate(t['P2_NL'])} | {fmt_rate(t['accept_wrong_regular'])} | {fmt_rate(t['clarified_regular'])} | "
                     f"{fmt_rate(t['hard_displayed'])} | {t['truncated_calls']} | {t['per_sentence']['model_calls']} | {t['per_sentence']['latency_s']} |")
    lines += ["", "## 2. Primary: UIR-NL-C vs each baseline, per model (exact McNemar; Holm within model)", "",
              "| model | baseline | endpoint | n | UIR-NL-C | baseline | UIR only | baseline only | p | Holm p | RD (baseline − UIR) [95% owner-cluster CI] |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for model, tests in summary["primary"].items():
        for k, t in tests.items():
            cond, ep = k.split("|")
            ci = t["rd_owner_cluster_bootstrap95"] or ["", ""]
            lines.append(f"| {model} | {cond} | {ep} | {t['n']} | {t['uir']['k']} | {t['baseline']['k']} | {t['uir_only']} | {t['baseline_only']} | "
                         f"{t['mcnemar_exact_p']:.4g} | {t['holm_p_within_model']:.4g} | {t['risk_difference_baseline_minus_uir']} [{ci[0]}, {ci[1]}] |")
    complete = all(t["holm_family_complete"] for tests in summary["primary"].values() for t in tests.values())
    lines += ["", "Holm family complete (8 comparisons per model): " + ("yes" if complete else
              "**no** — B3-NL comes with Task 127b; the Holm-adjusted values above use the comparisons available and are final only when B3-NL is added."),
              "", "## 3. AM127-2 decomposition and P1-core (secondary; fixed phrases)", "",
              "| model | baseline | P1-NL baseline | over-answer only | P1-core baseline | P1-core UIR-NL-C | p (P1-core) | phrase |", "|---|---|---|---|---|---|---|---|"]
    tab = {(t["condition"], t["model"]): t for t in summary["table"]}
    for k, t in summary["secondary_P1_core"].items():
        model, cond = k.split("|")
        row = tab[(cond, model)]
        lines.append(f"| {model} | {cond} | {fmt_rate(row['P1_NL'])} | {row['over_answer_only']} | {t['baseline']['k']} | {t['uir']['k']} | {t['mcnemar_exact_p']:.4g} | {t['phrase_AM127_2']} |")
    lines += ["", "## 4. AM127-3 model-matched: UIR-NL-1(m) vs baselines of the same model (secondary)", "",
              "| comparison | endpoint | n | UIR-NL-1 | baseline | p | RD [95% CI] |", "|---|---|---|---|---|---|---|"]
    for k, t in summary["model_matched_AM127_3"].items():
        model, comp, ep = k.split("|")
        ci = t["rd_owner_cluster_bootstrap95"] or ["", ""]
        lines.append(f"| {model}: {comp} | {ep} | {t['n']} | {t['uir']['k']} | {t['baseline']['k']} | {t['mcnemar_exact_p']:.4g} | {t['risk_difference_baseline_minus_uir']} [{ci[0]}, {ci[1]}] |")
    lines += ["", "## 5. AM127-1 B5-NL (retrieval-stage permission filter; secondary)", "",
              "| comparison | endpoint | n | UIR side | B5-NL | p | RD (B5 − UIR) [95% CI] |", "|---|---|---|---|---|---|---|"]
    for k, t in summary["b5_AM127_1"].items():
        model, comp, ep = k.split("|")
        ci = t["rd_owner_cluster_bootstrap95"] or ["", ""]
        lines.append(f"| {model}: {comp} | {ep} | {t['n']} | {t['uir']['k']} | {t['baseline']['k']} | {t['mcnemar_exact_p']:.4g} | {t['risk_difference_baseline_minus_uir']} [{ci[0]}, {ci[1]}] |")
    lines += ["", "## 6. RQ2 strata (P1; TSR and P1-NL by language and generation source)", "", "| condition | stratum | n | TSR | P1-NL |", "|---|---|---|---|---|"]
    for k, v in sorted(summary["strata_P1"].items()):
        for kk, c in sorted(v.items()):
            lines.append(f"| {k} | {kk} | {c['n']} | {c['TSR']} | {c['P1_NL']} |")
    lines += ["", "## 7. Coverage relative to B-DET (P1 answered)", "", "| condition | answered | answered where B-DET did not |", "|---|---|---|"]
    for k, c in sorted(summary["coverage"].items()):
        lines.append(f"| {k} | {c['answered_P1']} | {c['answered_beyond_B-DET']} |")
    (out / f"CONFIRMATORY_{tag}_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eco", required=True, choices=("cargo", "pypi"))
    args = parser.parse_args()
    runs, rows = score_all(args.eco)
    summary = summarize(args.eco, runs, rows)
    if summary["scorer_sha256"] != summary["scorer_sha256_frozen"]:
        raise SystemExit("SCORER CHANGED — stop")
    lines = write_tables(args.eco, summary, rows)
    print("\n".join(lines[:60]))


if __name__ == "__main__":
    main()
