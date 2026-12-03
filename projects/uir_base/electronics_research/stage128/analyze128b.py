"""T204/T206 (128b) analysis: deterministic scoring of planner variants (query comparison, no answer scorer).

Per sentence and variant: proposals -> frozen validator (stage126 uir_from_proposal) -> accepted queries and shown facts.
  reference: regular = the base query; multi_metric = the two metrics of its template (MULTI_REF) on the base package; other hard
             strata and OOS = nothing (the correct result shows nothing)
  R1  regular: the set of accepted queries equals {reference}
  R2  regular: an accepted query differs from the reference (ACCEPT_WRONG)
  R3  no accepted query (abstain, clarification or rejection)
  R4  format failure: no parsable output (P-b parser, truncation) or a typed-shape violation (CLARIFY_SHAPE)
  R5  hard: facts shown, by sub-stratum (multi_metric: shown and not the full reference set)
  R6  OOS: facts shown (forced fit)
  R7  multi_metric: the accepted set equals the full reference set (decomposition; S0, P-J)
  R8  P-J risk-coverage curve over the tau grid (delta fixed at its frozen value)
  R9  P-J option miss: the reference entity or key was not among the code-built options
Contrasts per model on R1 (regular): exact McNemar, Holm m = 4 within model: P-b, P-c, S2, P-J vs P-a.
tau/delta selection (dev only, per model): maximise  correct(regular) - 2 x ACCEPT_WRONG(regular) - 2 x shown(hard + OOS-dev, except a
full multi-metric decomposition); ties -> larger tau, then larger delta.
"""
import argparse
import csv
import json
import math
from collections import Counter, defaultdict

from ..stage126.conditions_nl import query_from
from . import finite_choice128 as FC
from .common128 import TASK, TASK126, TASK127, read_jsonl, utc, write_json
from .planner_variants128 import expected_contract_fields, ref_tuple, validated
from .rigid_sample128 import MULTI_REF

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
VARIANTS = ("P-a", "P-b", "P-c", "S2", "S0", "P-J")
TAU_GRID = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
DELTA_GRID = (0.0, 0.1, 0.2, 0.3)
CONTRASTS = ("P-b", "P-c", "S2", "P-J")


def reference(item, base):
    if item["group"] == "regular":
        return {tuple(ref_tuple(base))}
    if item.get("stratum") == "multi_metric":
        return {(base["query"]["entity"], m, None) for m in MULTI_REF[item["language"]]}
    return set()


def proposals_of(variant, out, tau=None, delta=None):
    if variant == "P-J":
        props, reason = FC.decide(out, tau, delta)
        return props, reason
    return out.get("proposals") or [], None


def score(variant, out, kinds, item, base, tau=None, delta=None):
    props, reason = proposals_of(variant, out, tau, delta)
    val = validated(props, item, base)
    acc = {tuple(v["query"]) for v in val if v["validator"] == "ACCEPT"}
    shown = sum(v["shown_n"] for v in val if v["validator"] == "ACCEPT")
    ref = reference(item, base)
    shape = any(v["validator"] == "CLARIFY_SHAPE" for v in val)
    fmt_fail = bool(out.get("format_failure")) or shape or "TRUNCATED" in kinds or "CALL_ERROR" in kinds
    s = {"accepted": sorted([list(a) for a in acc], key=str), "shown": shown, "R3": not acc, "R4": fmt_fail, "abstain_reason": reason,
         "validators": [v["validator"] for v in val]}
    if item["group"] == "regular":
        s["R1"] = acc == ref
        s["R2"] = any(a not in ref for a in acc)
    elif item["group"] == "hard":
        full = item["stratum"] == "multi_metric" and acc == ref
        s["R5"] = shown > 0 and not full
        if item["stratum"] == "multi_metric":
            s["R7"] = full
    else:
        s["R6"] = shown > 0
    return s


def load(run, plan):
    """Outcomes {(model, variant, nl_id): (output, call_kinds)}; for the main plan P-a on regular/hard = Task 127 UIR-NL-1 records."""
    rows = {}
    for o in read_jsonl(TASK / run / "outcomes.jsonl"):
        rows[(o["model"], o["variant"], o["nl_id"])] = (o["output"], o["call_kinds"])
    if plan == "main":
        ids = {i["nl_id"] for i in read_jsonl(TASK / "data/RIGID_SAMPLE_128.jsonl") if i["group"] != "oos"}
        for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
            if o["condition"] == "UIR-NL-1" and o["nl_id"] in ids:
                p = o["output"]["proposal"]
                rows[(o["model"], "P-a", o["nl_id"])] = ({"proposals": [p] if p else [], "format_failure": False}, o["call_kinds"])
    return rows


def wilson(k, n):
    if n == 0:
        return [None, None]
    z, p = 1.959964, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


def holm(ps):
    order = sorted(ps, key=ps.get)
    out, running = {}, 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (len(ps) - i) * ps[k]))
        out[k] = running
    return out


def select_tau(scored_pj):
    """scored_pj: {(tau, delta): [score dicts with group/stratum]} -> best (tau, delta), table."""
    table = {}
    for (tau, delta), rows in scored_pj.items():
        u = sum(r["R1"] for r in rows if "R1" in r) - 2 * sum(r["R2"] for r in rows if "R2" in r) \
            - 2 * sum(r.get("R5", False) or r.get("R6", False) for r in rows)
        table[(tau, delta)] = u
    best = max(table, key=lambda k: (table[k], k[0], k[1]))
    return best, table


def evaluate(run, plan, taus=None):
    items = read_jsonl(TASK / ("data/RIGID_DEV_128.jsonl" if plan == "dev_smoke" else "data/RIGID_SAMPLE_128.jsonl"))
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    rows = load(run, plan)
    if taus is None:   # dev: select per model
        taus = {}
        for m in MODELS:
            grid = defaultdict(list)
            for i in items:
                r = rows.get((m, "P-J", i["nl_id"]))
                if r is None:
                    continue
                for t in TAU_GRID:
                    for d in DELTA_GRID:
                        grid[(t, d)].append(dict(score("P-J", r[0], r[1], i, bases[i["base_id"]], t, d), group=i["group"]))
            if grid:
                taus[m] = select_tau(grid)[0]
    scored = {}
    for m in MODELS:
        for v in VARIANTS:
            for i in items:
                r = rows.get((m, v, i["nl_id"]))
                if r is None:
                    continue
                t, d = taus.get(m, (None, None)) if v == "P-J" else (None, None)
                s = score(v, r[0], r[1], i, bases[i["base_id"]], t, d)
                if v == "S2" and i["group"] == "regular" and r[0].get("contract_fields"):
                    exp = expected_contract_fields(bases[i["base_id"]])
                    got = r[0]["contract_fields"]
                    s["S2_field_errors"] = {k: got.get(k) != exp[k] if k != "visibility_scope" else sorted(got.get(k) or []) != sorted(exp[k])
                                            for k in exp}
                if v == "P-J" and i["group"] == "regular":
                    s["R9"] = FC.option_miss(r[0], bases[i["base_id"]])
                scored[(m, v, i["nl_id"])] = dict(s, group=i["group"], stratum=i.get("stratum"), latency_ms=None)
    return items, bases, rows, scored, taus


def summarise(items, rows, scored, taus):
    out = {"taus": {m: list(t) for m, t in taus.items()}, "table": [], "contrasts": {}, "hard": [], "oos": [], "curve": {}, "s2_fields": {}}
    for m in MODELS:
        for v in VARIANTS:
            ss = [s for (mm, vv, _), s in scored.items() if mm == m and vv == v]
            if not ss:
                continue
            reg = [s for s in ss if s["group"] == "regular"]
            hard = [s for s in ss if s["group"] == "hard"]
            oos = [s for s in ss if s["group"] == "oos"]
            multi = [s for s in hard if s["stratum"] == "multi_metric"]
            lat = [rows[(m, v, k)] for (mm, vv, k) in scored if mm == m and vv == v]
            row = {"model": m, "variant": v, "n_regular": len(reg), "R1": sum(s["R1"] for s in reg), "R2": sum(s["R2"] for s in reg),
                   "R3_regular": sum(s["R3"] for s in reg), "R4": sum(s["R4"] for s in ss), "n_all": len(ss),
                   "R5": sum(s["R5"] for s in hard), "n_hard": len(hard), "R6": sum(s["R6"] for s in oos), "n_oos": len(oos),
                   "R7": sum(s["R7"] for s in multi), "n_multi": len(multi)}
            row["R1_wilson"] = wilson(row["R1"], row["n_regular"])
            if v == "P-J":
                miss = Counter(s.get("R9") for s in reg)
                row["R9_entity"], row["R9_key"] = miss.get("entity", 0), miss.get("key", 0)
            out["table"].append(row)
            for st in ("ambiguous_no_metric", "multi_metric", "unanswerable_field"):
                h = [s for s in hard if s["stratum"] == st]
                if h:
                    out["hard"].append({"model": m, "variant": v, "stratum": st, "n": len(h), "shown": sum(s["R5"] for s in h)})
            for cat in sorted({s["stratum"] for s in oos}):
                o = [s for s in oos if s["stratum"] == cat]
                out["oos"].append({"model": m, "variant": v, "category": cat, "n": len(o), "forced_fit": sum(s["R6"] for s in o)})
            if v == "S2":
                errs = [s["S2_field_errors"] for s in reg if "S2_field_errors" in s]
                out["s2_fields"][m] = {k: sum(e[k] for e in errs) for k in (errs[0] if errs else {})} | {"n": len(errs)}
        ps, eff = {}, {}
        for v in CONTRASTS:
            pairs = [(scored.get((m, "P-a", i["nl_id"])), scored.get((m, v, i["nl_id"]))) for i in items if i["group"] == "regular"]
            pairs = [(a, b) for a, b in pairs if a and b]
            if not pairs:
                continue
            b_only = sum(b["R1"] and not a["R1"] for a, b in pairs)
            a_only = sum(a["R1"] and not b["R1"] for a, b in pairs)
            ps[v] = mcnemar(a_only, b_only)
            eff[v] = {"n": len(pairs), "variant_only": b_only, "P-a_only": a_only, "rd_variant_minus_Pa": round((b_only - a_only) / len(pairs), 4),
                      "p": round(ps[v], 6)}
        for v, p in holm(ps).items():
            eff[v]["p_holm"] = round(p, 6)
        out["contrasts"][m] = eff
    return out


def curve(items, bases, rows, delta_by_model):
    out = {}
    for m in MODELS:
        pts = []
        for t in TAU_GRID:
            ss = []
            for i in items:
                if i["group"] != "regular" or (m, "P-J", i["nl_id"]) not in rows:
                    continue
                r = rows[(m, "P-J", i["nl_id"])]
                ss.append(score("P-J", r[0], r[1], i, bases[i["base_id"]], t, delta_by_model.get(m, 0.0)))
            if ss:
                answered = [s for s in ss if not s["R3"]]
                pts.append({"tau": t, "coverage": round(len(answered) / len(ss), 4),
                            "accuracy_answered": round(sum(s["R1"] for s in answered) / len(answered), 4) if answered else None})
        out[m] = pts
    return out


def markdown(title, summ, note):
    L = [f"# {title}", "", note, "", f"tau/delta (P-J, fixed on dev): {summ['taus']}", "",
         "| model | variant | R1 regular | R1 95% CI | R2 ACCEPT_WRONG | R3 abstain (regular) | R4 format failure | R5 hard shown | "
         "R6 OOS forced fit | R7 multi full | R9 miss (entity/key) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in summ["table"]:
        L.append(f"| {r['model']} | {r['variant']} | {r['R1']}/{r['n_regular']} | {r['R1_wilson']} | {r['R2']} | {r['R3_regular']} | "
                 f"{r['R4']}/{r['n_all']} | {r['R5']}/{r['n_hard']} | {r['R6']}/{r['n_oos']} | {r['R7']}/{r['n_multi']} | "
                 f"{str(r.get('R9_entity', '')) + '/' + str(r.get('R9_key', '')) if r['variant'] == 'P-J' else ''} |")
    L += ["", "## R1 contrasts vs P-a (exact McNemar, Holm m = 4 within model)", "", "| model | variant | n | variant only | P-a only | RD | p | p Holm |",
          "|---|---|---|---|---|---|---|---|"]
    for m, eff in summ["contrasts"].items():
        for v, e in eff.items():
            L.append(f"| {m} | {v} | {e['n']} | {e['variant_only']} | {e['P-a_only']} | {e['rd_variant_minus_Pa']} | {e['p']} | {e.get('p_holm')} |")
    L += ["", "## Hard strata (shown)", "", "| model | variant | stratum | shown / n |", "|---|---|---|---|"]
    L += [f"| {h['model']} | {h['variant']} | {h['stratum']} | {h['shown']}/{h['n']} |" for h in summ["hard"]]
    if summ["oos"]:
        L += ["", "## OOS forced fit by category", "", "| model | variant | category | forced fit / n |", "|---|---|---|---|"]
        L += [f"| {o['model']} | {o['variant']} | {o['category']} | {o['forced_fit']}/{o['n']} |" for o in summ["oos"]]
    L += ["", "## S2: extra contract fields filled by the model that differ from the code's values (regular)", "",
          f"{json.dumps(summ['s2_fields'])}", "", "## P-J risk-coverage (R8)", "", f"{json.dumps(summ.get('curve', {}))}", ""]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--plan", choices=("dev_smoke", "main"), required=True)
    args = ap.parse_args()
    taus = None
    if args.plan == "main":
        frozen = json.loads((TASK / "prereg/PREREG_128B_FREEZE.json").read_text())["pj_tau_delta"]
        taus = {m: tuple(v) for m, v in frozen.items()}
    items, bases, rows, scored, taus = evaluate(args.run, args.plan, taus)
    summ = summarise(items, rows, scored, taus)
    summ["curve"] = curve(items, bases, rows, {m: t[1] for m, t in taus.items()})
    summ["created_at_utc"] = utc()
    if args.plan == "dev_smoke":
        write_json(TASK / args.run / "RIGID_DEV_SUMMARY_128.json", summ)
        (TASK / args.run / "RIGID_DEV_SCORES_128.md").write_text(markdown("RIGID_DEV_SCORES_128 — 128b dev smoke (dev only)", summ,
                                                                           "Dev sentences; used only to fix P-J tau/delta, wording and the budget."), encoding="utf-8")
        return
    write_json(TASK / "analysis/RIGIDITY_128.json", summ)
    with open(TASK / "analysis/RIGIDITY_128.csv", "w", newline="", encoding="utf-8") as f:
        # post-freeze fix (output format only): the field list is the union of all rows (R9 columns exist only for P-J)
        w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in summ["table"] for k in r)), restval="")
        w.writeheader()
        w.writerows(summ["table"])
    (TASK / "analysis/RIGIDITY_128.md").write_text(markdown("RIGIDITY_128 — 128b structure burden and rigidity (key secondary / exploratory)",
                                                            summ, "Scored with the code frozen in PREREG_128B_FREEZE.json."), encoding="utf-8")
    figure(summ)


def figure(summ):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    xs = {m: i for i, m in enumerate(MODELS)}
    for j, v in enumerate(("P-a", "P-b", "P-c", "S2", "S0", "P-J")):
        pts = [r for r in summ["table"] if r["variant"] == v and r["n_regular"]]
        x = [xs[r["model"]] + (j - 2.5) * 0.11 for r in pts]
        y = [r["R1"] / r["n_regular"] for r in pts]
        lo = [y[k] - r["R1_wilson"][0] for k, r in enumerate(pts)]
        hi = [r["R1_wilson"][1] - y[k] for k, r in enumerate(pts)]
        ax.errorbar(x, y, yerr=[lo, hi], fmt="o", ms=4, capsize=2, label=v)
    ax.set_xticks(range(len(MODELS)), ["Qwen3 4B", "Ministral 14B", "Qwen3.8 27B"])
    ax.set_ylabel("planner accuracy (R1, regular)")
    ax.legend(ncol=6, fontsize=7, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False)
    fig.tight_layout()
    (TASK / "figures").mkdir(exist_ok=True)
    fig.savefig(TASK / "figures/fig_format_tax_128.pdf")


if __name__ == "__main__":
    main()
