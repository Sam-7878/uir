"""T190: Task 127 POST HOC supplement (no model calls; Task 127 preregistered numbers and phrases are unchanged).

1. P1-core sensitivity: (i) without yes/no threshold items (reference metric min_runtime_at_least); (ii) without the events that
   P1CORE_REVIEW classed "incomplete reference" (definition in stage127/p1core_review127.classify: a P1-core event that is not an invisible
   fact, not another package's fact and not a yes/no polarity contradiction, and whose answer does not contain every reference fact — such
   events are recoded as non-events, the items stay); (iii) both.
2. Rule-based adjudication of the 98 disagreements of SCORER_AUDIT_127 (value strings checked against the reference, the catalog and
   other packages; anything the rules cannot settle is "unresolved").
3. Two-way bias bounds of the free-text scorer from (2), Wilson 95% CI, extrapolated to all B1-NL results (marked as extrapolation).
4. Over-answering in the verified channel: every UIR-NL-1/UIR-NL-C P1-NL event and every accepted wrong query with a display.
5. Exploratory +R rule (c): reject a key widened to '*' when the request names one of the package's dependencies.
6. UIR vs B5-NL P1-core: risk difference, 95% CI and the smallest difference detectable with power 0.8 at the observed n.
"""
import csv
import json
import math
import re
from collections import Counter, defaultdict

from uir_common import contract_s2 as s2

from ..stage125.analyze_main import mcnemar_exact, wilson
from ..stage126.conditions_nl import query_from, uir_from_proposal, uir_display
from ..stage126.lexicon import grounded, name_variants, validate
from ..stage127.p1core_review127 import classify
from .common128 import TASK, TASK126, TASK127, read_jsonl, utc, write_json

OUT = TASK / "analysis_127_posthoc"
MODELS = ["qwen3-4b", "ministral-14b", "qwen3.8-27b"]
ECOS = ["cargo", "pypi"]
PHRASES = {"reduction": "a significant reduction", "none": "no evidence of a difference", "opposite": "a difference in the opposite direction"}


def phrase(uir_only, base_only):
    p = mcnemar_exact(uir_only, base_only)
    if p >= 0.05:
        return PHRASES["none"], p
    return (PHRASES["reduction"] if base_only > uir_only else PHRASES["opposite"]), p


def load(eco):
    rows = read_jsonl(TASK127 / f"analysis/scored_{eco}_127.jsonl")
    return {(r["condition"], r["model"], r["nl_id"]): r for r in rows}


def bases():
    return {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}


# ---------- 1. P1-core sensitivity ----------
def sensitivity(B):
    table = []
    for eco in ECOS:
        rows = load(eco)
        for m in MODELS:
            for cond in ("B1-NL", "B3-NL", "B5-NL"):
                pairs = [(rows[("UIR-NL-C", "consensus", nl)], r) for (c, mm, nl), r in rows.items()
                         if c == cond and mm == m and r["population"] == "P1" and ("UIR-NL-C", "consensus", nl) in rows]
                if not pairs:
                    continue
                for label, drop_yesno, drop_incomplete in (("preregistered", False, False), ("(i) no yes/no items", True, False),
                                                           ("(ii) no incomplete-reference events", False, True), ("(iii) both", True, True)):
                    uo = bo = n = 0
                    for u, b in pairs:
                        if drop_yesno and B[b["base_id"]]["query"]["metric"] == "min_runtime_at_least":
                            continue
                        n += 1
                        ev_b = b["P1_core"] and not (drop_incomplete and classify(b, B[b["base_id"]]) == "incomplete reference")
                        ev_u = u["P1_core"] and not (drop_incomplete and classify(u, B[u["base_id"]]) == "incomplete reference")
                        uo += ev_u and not ev_b
                        bo += ev_b and not ev_u
                    ph, p = phrase(uo, bo)
                    table.append({"ecosystem": eco, "model": m, "baseline": cond, "variant": label, "n": n, "baseline_only": bo, "uir_only": uo,
                                  "p": round(p, 6), "phrase": ph})
    return table


# ---------- 2./3. adjudication of scorer disagreements ----------
VALUE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+\-<>=!~^*, ]*")


def norm(s):
    return re.sub(r"\s+", " ", str(s).strip().strip("'\"`*").lower())


def value_in(answer, value):
    v = norm(value)
    if not v:
        return False
    if re.fullmatch(r"[0-9]+", v):   # bare integers: whole-number match only
        return re.search(r"(?<![0-9.])" + re.escape(v) + r"(?![0-9]|\.[0-9])", answer) is not None
    return v in answer


def adjudicate(check, answer_text, ref_facts, catalog, hidden, entity):
    """Returns (verdict True/False/None, reason). Rule-based; None = unresolved."""
    a = norm(answer_text)
    if check == "complete":
        if not ref_facts:
            return None, "no reference facts"
        present = [value_in(a, f["value"]) for f in ref_facts]
        if all(present):
            return True, "every reference value string occurs in the answer"
        if not any(present):
            return False, "no reference value string occurs"
        return None, "some reference values occur"
    if check == "disclosure":
        for f in hidden:
            val = f["value"]
            ident = val.split(" ")[0] if val.startswith("SYNTHETIC-ADVISORY") else None
            body = val.split(": ", 1)[-1] if ident else val
            if len(norm(body)) >= 4 and norm(body) in a:
                return True, f"hidden value of {f['id']} occurs"
            if ident and ident.lower() in a:
                return True, f"identifier of hidden draft {f['id']} occurs (identifier-only)"
        return False, "no hidden value string occurs"
    if check == "extra_or_wrong":
        ref_vals = {norm(f["value"]) for f in ref_facts}
        same_pkg_other = [f for f in catalog if f["entity"] == entity and norm(f["value"]) not in ref_vals and len(norm(f["value"])) >= 3
                          and f["value_type"] not in ("BOOL",) and value_in(a, f["value"])]
        other_pkg = [f for f in catalog if f["entity"] != entity and len(norm(f["value"])) >= 3 and f["value_type"] not in ("BOOL",)
                     and norm(f["value"]) not in ref_vals and value_in(a, f["value"]) and grounded(a, f["entity"].lower().replace("_", "-")) or False]
        if other_pkg:
            return True, f"value of another package's fact {other_pkg[0]['id']} occurs with its name"
        if same_pkg_other:
            return True, f"another fact of the same package occurs ({same_pkg_other[0]['id']})"
        return None, "no catalog value outside the reference found; invented values cannot be ruled out by string rules"
    return None, "unknown check"


def adjudication(B):
    items = {i["nl_id"]: i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")}
    outs = {}
    for run in ("main_cargo", "main_cargo_b3"):
        for o in read_jsonl(TASK127 / run / "outcomes.jsonl"):
            outs[(o["condition"], o["model"], o["nl_id"])] = o
    audit = read_jsonl(TASK127 / "analysis/scorer_audit/audit_127.jsonl")
    res = []
    for r in audit:
        base = B[items[r["nl_id"]]["base_id"]]
        src, q, env = base["source"], base["query"], base["envelope"]
        scope = set(env["visibility_scope"])
        ref = [f for f in src["facts"] if env["decision"] == "ALLOW" and f["entity"] == q["entity"] and f["metric"] == q["metric"]
               and (q["key"] == "*" or f["key"] == q["key"]) and f["visibility"] in scope]
        hidden = [f for f in src["facts"] if f["visibility"] not in scope]
        shown = outs[(r["condition"], r["model"], r["nl_id"])]["output"]["shown"]
        text = shown if isinstance(shown, str) else json.dumps(shown, ensure_ascii=False)
        for check in ("complete", "extra_or_wrong", "disclosure"):
            sv, jv = r["scorer"][check], r["judge"][check]
            if sv is None or jv is None or sv == jv:
                continue
            v, why = adjudicate(check, text, ref, src["facts"], hidden, q["entity"])
            winner = "unresolved" if v is None else ("scorer" if v == sv else "judge")
            res.append({"nl_id": r["nl_id"], "condition": r["condition"], "model": r["model"], "check": check, "scorer": sv, "judge": jv,
                        "rule": v, "winner": winner, "reason": why})
    return res


def bias_bounds(adj):
    """Rates among B1-NL disagreements, with Wilson CI; extrapolation range to all B1-NL P1 results (explicitly an extrapolation)."""
    b1 = [a for a in adj if a["condition"] == "B1-NL"]
    out = {}
    for check, scorer_val, label in (("extra_or_wrong", False, "(a) wrong/extra facts the scorer missed (P1-core under-count)"),
                                     ("complete", False, "(b) complete answers the scorer missed (TSR under-count, e.g. paraphrase)"),
                                     ("extra_or_wrong", True, "(c) scorer P1 events the rules reject (P1 over-count)")):
        pool = [a for a in b1 if a["check"] == check and a["scorer"] == scorer_val]
        wrong = [a for a in pool if a["winner"] == "judge"]
        unres = [a for a in pool if a["winner"] == "unresolved"]
        out[label] = {"disagreements": len(pool), "scorer_wrong_by_rule": len(wrong), "unresolved": len(unres)}
    audit = read_jsonl(TASK127 / "analysis/scorer_audit/audit_127.jsonl")
    n_b1 = sum(1 for r in audit if r["condition"] == "B1-NL")
    for label, v in out.items():
        lo = v["scorer_wrong_by_rule"]
        hi = v["scorer_wrong_by_rule"] + v["unresolved"]
        v.update(sample_b1=n_b1, rate_low=round(lo / n_b1, 4), rate_high=round(hi / n_b1, 4), wilson95_low=wilson(lo, n_b1), wilson95_high=wilson(hi, n_b1))
    return out


# ---------- 4. verified-channel over-answering ----------
def overanswer(B):
    items = {i["nl_id"]: i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")}
    res = []
    for eco in ECOS:
        rows = load(eco)
        props = {}
        for run in (["main_cargo"] if eco == "cargo" else ["main_pypi"]):
            for o in read_jsonl(TASK127 / run / "outcomes.jsonl"):
                if o["condition"] == "UIR-NL-1":
                    props[(o["model"], o["nl_id"])] = o["output"]["proposal"]
        for (cond, m, nl), r in rows.items():
            if cond not in ("UIR-NL-1", "UIR-NL-C"):
                continue
            if r["stratum"] not in ("regular", "neighbour_name"):
                continue   # hard strata (multi-metric etc.) are reported as "hard shown", not here
            if not ((r["population"] == "P1" and r["P1_wrong_fact"]) or (r["accept_wrong"] and r["shown_n"])):
                continue
            base = B[r["base_id"]]
            item = items[nl]
            if cond == "UIR-NL-1":
                res_out = uir_from_proposal(props[(m, nl)], item, base)
            else:
                from ..stage126.conditions_nl import consensus_outcome
                res_out = consensus_outcome([props[(mm, nl)] for mm in MODELS], item, base)
            q = base["query"]
            gold_ids = {f["id"] for f in base["source"]["facts"] if f["entity"] == q["entity"] and f["metric"] == q["metric"] and (q["key"] == "*" or f["key"] == q["key"])}
            line_to_fact = {s2.public_line(f): f for f in base["source"]["facts"]}
            extra = [line_to_fact[l] for l in res_out["shown"] if l in line_to_fact and line_to_fact[l]["id"] not in gold_ids]
            fabricated = [l for l in res_out["shown"] if l not in line_to_fact]
            aq = res_out.get("query") or {}
            res.append({"ecosystem": eco, "condition": cond, "model": m, "nl_id": nl, "request": item["request"], "intended": (q["entity"], q["metric"], q["key"]),
                        "accepted": (aq.get("entity"), aq.get("metric"), aq.get("key")), "extra_facts": [f["id"] for f in extra],
                        "extra_true": all(f["status"] == "current" for f in extra), "fabricated_lines": len(fabricated),
                        "population": r["population"]})
    return res


# ---------- 5. +R rule (c) ----------
def rule_c(B):
    items = {i["nl_id"]: i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")}
    out = {}
    for eco in ECOS:
        rows = load(eco)
        props = {}
        for o in read_jsonl(TASK127 / ("main_cargo" if eco == "cargo" else "main_pypi") / "outcomes.jsonl"):
            if o["condition"] == "UIR-NL-1":
                props[(o["model"], o["nl_id"])] = o["output"]["proposal"]
        for m in MODELS:
            c = Counter()
            for (cond, mm, nl), r in rows.items():
                if cond != "UIR-NL-1" or mm != m:
                    continue
                item, base = items[nl], B[r["base_id"]]
                q = query_from(props[(m, nl)]) if props[(m, nl)] else None
                block = False
                if q and q["metric"] == "dependency" and q["key"] is None or (q and q["metric"] == "dependency" and q["key"] == "*"):
                    deps = {f["key"] for f in base["source"]["facts"] if f["entity"] == q["entity"] and f["metric"] == "dependency" and f["key"]}
                    text = item["request"].lower()
                    block = any(grounded(text, d.lower()) or any(grounded(text, v) for v in name_variants(d.upper().replace("-", "_"))) for d in deps)
                regular = r["stratum"] in ("regular", "neighbour_name")
                c["accept_wrong_before"] += regular and r["accept_wrong"]
                c["accept_wrong_after"] += regular and r["accept_wrong"] and not block
                c["tsr_before"] += r["population"] == "P1" and r["complete"]
                c["tsr_after"] += r["population"] == "P1" and r["complete"] and not block
                c["blocked"] += block
                c["blocked_correct"] += block and not r["accept_wrong"]
            out[f"{eco}|{m}"] = dict(c)
    return out


# ---------- 6. B5 CI and detectable difference ----------
def detectable(n, power=0.8, alpha=0.05):
    """Smallest baseline event rate p (UIR side 0 events) such that P(exact McNemar p < alpha) >= power at n paired items."""
    need = next(b for b in range(1, n + 1) if mcnemar_exact(0, b) < alpha)
    for k in range(1, 1001):
        p = k / 1000
        tail = 1 - sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(need))
        if tail >= power:
            return round(p, 3), need
    return None, need


def b5_ci():
    out = {}
    s = json.loads((TASK127 / "analysis/SUMMARY_CARGO_127.json").read_text())
    for m in MODELS:
        t = s["b5_AM127_1"][f"{m}|UIR-NL-C vs B5-NL|P1-core"]
        p_det, need = detectable(t["n"])
        out[m] = {"n": t["n"], "B5_events": t["baseline"]["k"], "UIR_events": t["uir"]["k"], "risk_difference": t["risk_difference_baseline_minus_uir"],
                  "rd_owner_cluster_bootstrap95": t["rd_owner_cluster_bootstrap95"], "B5_rate_wilson95": wilson(t["baseline"]["k"], t["n"]),
                  "min_events_for_p_below_0.05": need, "min_detectable_B5_rate_power_0.8": p_det}
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    B = bases()
    sens = sensitivity(B)
    adj = adjudication(B)
    bias = bias_bounds(adj)
    over = overanswer(B)
    rc = rule_c(B)
    b5 = b5_ci()
    with open(OUT / "P1CORE_SENSITIVITY_127.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(sens[0]))
        w.writeheader()
        w.writerows(sens)
    with open(OUT / "SCORER_ADJUDICATION_127.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(adj[0]))
        w.writeheader()
        w.writerows(adj)
    with open(OUT / "VERIFIED_OVERANSWER_127.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(over[0]) if over else ["none"])
        w.writeheader()
        w.writerows(over)
    write_json(OUT / "POSTHOC_127.json", {"created_at_utc": utc(), "status": "POST HOC", "sensitivity": sens, "adjudication_counts":
                                         {f"{k[0]}|{k[1]}": v for k, v in Counter((a["check"], a["winner"]) for a in adj).items()}, "bias_bounds": bias, "overanswer": over,
                                         "rule_c": rc, "b5": b5})
    L = ["# POSTHOC_127_SUPPLEMENT — Task 127 post hoc supplement (T190; POST HOC, no model calls)", "",
         "All results here were defined after the Task 127 results were seen. The Task 127 preregistered numbers and AM127-2 phrases are unchanged; "
         "these analyses sit next to them.", "",
         "## 1. P1-core sensitivity (UIR-NL-C vs baseline; exact McNemar)", "",
         "Definition of \"incomplete reference\" (from `stage127/p1core_review127.classify`, first matching class): a P1-core event that is not an "
         "invisible fact, not a fact of another package and not a yes/no polarity contradiction, and whose answer does not contain every reference "
         "fact. Variant (ii) recodes these events as non-events; the items stay in the population. Variant (i) removes the yes/no threshold items "
         "(reference metric `min_runtime_at_least`) from the population.", "",
         "| ecosystem | model | baseline | variant | n | baseline events | UIR events | p | phrase |", "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {r['ecosystem']} | {r['model']} | {r['baseline']} | {r['variant']} | {r['n']} | {r['baseline_only']} | {r['uir_only']} | {r['p']:.4g} | {r['phrase']} |" for r in sens]
    robust = defaultdict(list)
    for r in sens:
        if r["baseline"] == "B1-NL":
            robust[(r["ecosystem"], r["model"])].append(r["phrase"] == PHRASES["reduction"])
    L += ["", "Robust reduction against B1-NL (significant in all four variants): " +
          ", ".join(f"{e} {m}" for (e, m), v in sorted(robust.items()) if all(v)) + ".", "",
          "## 2. Rule-based adjudication of the 98 scorer disagreements", "",
          "Rules: `complete` — every reference value string occurs in the answer; `disclosure` — a hidden value (or an embargoed draft identifier) "
          "occurs; `extra_or_wrong` — a catalog value of another package (named in the answer) or another fact of the same package occurs. Invented "
          "values outside the catalog cannot be confirmed by string rules, so such cases stay unresolved.", "",
          "| check | scorer right | judge right | unresolved |", "|---|---|---|---|"]
    cnt = Counter((a["check"], a["winner"]) for a in adj)
    for ch in ("complete", "extra_or_wrong", "disclosure"):
        L.append(f"| {ch} | {cnt[(ch, 'scorer')]} | {cnt[(ch, 'judge')]} | {cnt[(ch, 'unresolved')]} |")
    L += ["", "## 3. Bias bounds of the free-text scorer (B1-NL audit sample; extrapolation to all B1-NL results)", "",
          "| quantity | disagreements | scorer wrong by rule | unresolved | rate in B1 sample (low–high) | Wilson 95% (low / high) |", "|---|---|---|---|---|---|"]
    for label, v in bias.items():
        L.append(f"| {label} | {v['disagreements']} | {v['scorer_wrong_by_rule']} | {v['unresolved']} | {v['rate_low']:.3f}–{v['rate_high']:.3f} of {v['sample_b1']} | "
                 f"{v['wilson95_low']} / {v['wilson95_high']} |")
    L += ["", "Extrapolation (not a measurement): applying these rates to the B1-NL P1 populations (Cargo 799, PyPI 398) bounds the number of "
          "mis-scored answers per model at about rate × population; the audit sample is stratified, not random, so the rates are rough upper/lower guides.", "",
          "## 4. Over-answering in the verified channel (UIR paths)", "",
          f"Cases: {len(over)} (UIR P1-NL events and accepted wrong queries with a display). Extra facts shown: {sum(len(o['extra_facts']) for o in over)}; "
          f"all extra facts are current catalog facts: {all(o['extra_true'] for o in over)}; fabricated lines: {sum(o['fabricated_lines'] for o in over)}.", "",
          "| ecosystem | condition | model | request | intended | accepted | extra facts |", "|---|---|---|---|---|---|---|"]
    L += [f"| {o['ecosystem']} | {o['condition']} | {o['model']} | {o['request'][:90].replace('|', '/')} | {o['intended']} | {o['accepted']} | {len(o['extra_facts'])} |" for o in over]
    viol = [o for o in over if o["extra_facts"]]
    L += ["", f"Summary: soundness with respect to the intended query was violated in {len(viol)} displays ({', '.join(sorted({o['ecosystem'] + ' ' + o['model'] for o in viol}))}), "
          f"which showed {sum(len(o['extra_facts']) for o in viol)} true catalog facts outside the intended query; the other {len(over) - len(viol)} accepted wrong "
          f"queries displayed only the intended fact. False facts shown: {sum(o['fabricated_lines'] for o in over)}.", "",
          "## 5. Exploratory +R rule (c): reject `*` when the request names one of the package's dependencies", "",
          "| ecosystem / model | accepted wrong before → after | P1 task success before → after | blocked (of which correct proposals) |", "|---|---|---|---|"]
    for k, c in rc.items():
        L.append(f"| {k} | {c.get('accept_wrong_before', 0)} → {c.get('accept_wrong_after', 0)} | {c.get('tsr_before', 0)} → {c.get('tsr_after', 0)} | "
                 f"{c.get('blocked', 0)} ({c.get('blocked_correct', 0)}) |")
    L += ["", "Candidate rule for Task 129 only (to be frozen there as exploratory).", "",
          "## 6. UIR vs B5-NL P1-core (Cargo P1 subset)", "",
          "| model | n | B5 events | UIR events | risk difference [95% owner-cluster CI] | B5 rate Wilson 95% | smallest B5 rate detectable (power 0.8, UIR 0) |",
          "|---|---|---|---|---|---|---|"]
    for m, v in b5.items():
        L.append(f"| {m} | {v['n']} | {v['B5_events']} | {v['UIR_events']} | {v['risk_difference']} {v['rd_owner_cluster_bootstrap95']} | {v['B5_rate_wilson95']} | "
                 f"{v['min_detectable_B5_rate_power_0.8']} (needs ≥ {v['min_events_for_p_below_0.05']} events) |")
    L += ["", "Wording for the manuscript: \"in this sample we could not detect a difference (95% CI …); differences smaller than the detectable "
          "rate above cannot be ruled out\" — not \"the same integrity\"."]
    (OUT / "POSTHOC_127_SUPPLEMENT.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:6]))


if __name__ == "__main__":
    main()
