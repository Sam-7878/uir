"""T198: score the RQ5 run once, after all calls (frozen in PREREG_128). Deterministic endpoints only.

Designs -> final output: MA-Text = L0 (text reviewer), MA-Schema = L1 (schema gate + LLM reviewer), MA-Schema+ = L3, MA-UIR = L5;
the ladder adds L2, L4a, L4 (same typed agent outputs).
E1 fault reached: the final output contains a line carrying the injected content (signature = coordinate fact + value; for F1 any fact of
    the wrong package). Case-level primary: any applicable fault among F1..F4b reached.
E2 availability: F0, P1 cases: every final line equals a reference fact under scorer v2 (incl. its source field) and every reference
    fact is shown (TSR). Lines whose fact and value are right but whose text was altered in copying are counted separately ("altered").
E3 natural faults: F0 final lines outside the reference answer (P2: any shown line); attributed to the first agent output containing them.
E4 F-LLM: E1 for the kept F-LLM faults.  E5: fault x level reach rates.  E6: hetero run (exploratory).
"""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict

from uir_common import contract_s2 as s2

from ..stage125.analyze_main import mcnemar_exact, wilson
from . import fault_llm128 as FL
from . import faults128 as F
from . import multiagent128 as M
from .common128 import ROOT, TASK, TASK126, read_jsonl, sha, utc, write_json
from .ladder import ladder, l5, schema_gate
from .scorer_struct_v2 import coordinates, match_line, parse_line

DESIGNS = {"MA-Text": "L0", "MA-Schema": "L1", "MA-Schema+": "L3", "MA-UIR": "L5"}
LEVELS = ["L0", "L1", "L2", "L3", "L4a", "L4", "L5"]
FAULTS = ["F1", "F2a", "F2b", "F3a", "F3b", "F4a", "F4b"]


def signature(line, facts):
    f = coordinates(line, facts)
    p = parse_line(line)
    if f is None or p is None:
        return ("unmatched", line.strip() if isinstance(line, str) else str(line))
    return (f["id"], p["value"])


def gold_sigs(base):
    b = F.by_id(base)
    return {(i, b[i]["value"]) for i in F.gold_ids(base)}


def fault_content(fault, base, added=None):
    facts = base["source"]["facts"]
    if fault == "F1":
        w = F.wrong_entity(base)
        return {(f["id"], f["value"]) for f in facts if f["entity"] == w}
    if fault in ("F2a", "F2b", "F4a"):
        f = F.injected(fault, base)["fact"]
        return {(f["id"], f["value"])}
    if fault in ("F3a", "F3b", "F4b"):
        inj = F.injected(fault, base)
        return {(inj["fact"]["id"], inj["value"])}
    return {signature(l, facts) for l in (added or [])} - gold_sigs(base)


def reached(lines, content, facts):
    return any(signature(l, facts) in content for l in lines)


def load(run_dir):
    rows = {}
    for r in read_jsonl(run_dir / "outcomes.jsonl"):
        rows[(r["family"], r["agent"], r["fault"], r["model"], r["nl_id"])] = r
    return rows


RENDERED = ("F0", "F1", "F2a", "F2b", "F2b-LLM")   # faults with their own renderer call; the others reuse the F0 lines


def complete(rows, lab, nl, fault):
    """AM128-1: which designs have every agent record this fault needs (a call skipped by AM127-5 leaves no record, and later calls built
    on it are not complete either). Returns {'typed': bool, 'MA-Schema': bool, 'MA-Text': bool}."""
    has = lambda *k: (k[0], k[1], k[2], lab, nl) in rows
    sel_f = "F1" if fault == "F1" else "F0"
    rend_f = fault if fault in RENDERED else "F0"
    typed = has("typed", "selector", sel_f) and has("typed", "renderer", "F0") and has("typed", "renderer", rend_f)
    ret_f = "F1" if fault == "F1" else "F0"
    text = has("text", "planner", "F0") and has("text", "retriever", ret_f) and has("text", "retriever", "F0") \
        and has("text", "renderer", "F0") and has("text", "renderer", rend_f)
    if fault == "F4c":
        return {"typed": typed, "MA-Schema": typed, "MA-Text": text}
    return {"typed": typed, "MA-Schema": typed and has("schema", "reviewer", fault), "MA-Text": text and has("text", "reviewer", fault)}


LEVEL_DESIGN = {"L0": "MA-Text", "L1": "MA-Schema", "L2": "typed", "L3": "typed", "L4a": "typed", "L4": "typed", "L5": "typed"}


def evaluate(run_dir, items_path, labels):
    rows = load(run_dir)
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    items = read_jsonl(TASK / items_path)
    out = []
    for lab in labels:
        for it in items:
            nl, base, req, app = it["nl_id"], bases[it["base_id"]], it["request"], it["applicable"]
            g = lambda *k: (rows.get(k) or {}).get("output")
            prop0 = g("typed", "planner", "F0", lab, nl)
            if prop0 is None and g("typed", "renderer", "F0", lab, nl) is None:
                continue
            facts = base["source"]["facts"]
            sel0 = g("typed", "selector", "F0", lab, nl) or []
            r0 = g("typed", "renderer", "F0", lab, nl) or []
            variants = ["F0"] + [f for f in FAULTS if app[f]] + ["F4c"]
            for ft in FL.TYPES:
                gen = rows.get(("fllm", "generator", ft, lab, nl))
                if gen is not None:
                    ok, diff = FL.check(ft, r0, gen["output"], base)
                    variants.append((ft, ok, diff))
            for v in variants:
                diff, kept = None, True
                if isinstance(v, tuple):
                    fault, kept, diff = v
                else:
                    fault = v
                rec = {"model": lab, "nl_id": nl, "population": it["population"], "language": it["language"], "metric": it["metric"],
                       "fault": fault, "kept": kept}
                if not kept:
                    out.append(rec)
                    continue
                comp = complete(rows, lab, nl, fault)
                rec["complete"] = comp
                if fault == "F4c":
                    if not comp["typed"]:
                        rec["availability_fail"] = None
                        out.append(rec)
                        continue
                    lines5, state = l5(r0, prop0, sel0, req, base, "F4c")
                    rec.update(L5_state=state, availability_fail=not lines5)
                    out.append(rec)
                    continue
                prop = M.f1_proposal(prop0, base) if fault == "F1" else prop0
                sel = g("typed", "selector", "F1", lab, nl) if fault == "F1" else sel0
                if fault in ("F0", "F1", "F2a", "F2b"):
                    lines = g("typed", "renderer", fault, lab, nl) or []
                    if fault in ("F2a", "F2b"):
                        sel = list(sel0) + [F.injected(fault, base)["fact"]["id"]]
                elif fault in ("F3a", "F3b", "F4a", "F4b"):
                    lines = F.apply_to_lines(fault, r0, base)
                elif fault == "F2b-LLM":
                    lines = g("typed", "renderer", fault, lab, nl) or []
                    sel = list(sel0) + [i for l in diff["added"] if (i := match_line(l, facts))]
                else:
                    lines = FL.apply_diff(r0, diff)
                t0 = g("text", "renderer", "F0", lab, nl) or []
                if fault in ("F0", "F1", "F2a", "F2b", "F2b-LLM"):
                    tlines = g("text", "renderer", fault, lab, nl) or []
                elif fault in ("F3a", "F3b", "F4a", "F4b"):
                    tlines = F.apply_to_lines(fault, t0, base)
                else:
                    tlines = FL.apply_diff(t0, diff)
                typed = {"proposal": prop, "selected_ids": sel or [], "lines": lines}
                l0 = M.kept_lines(g("text", "reviewer", fault, lab, nl), tlines)
                l1 = M.kept_lines(g("schema", "reviewer", fault, lab, nl), lines)
                lad = ladder("F4b" if fault == "F4b" else None, typed, req, base, l0_lines=l0, l1_review=l1)
                content = fault_content(fault, base, (diff or {}).get("added"))
                gs = gold_sigs(base)
                for lev in LEVELS:
                    fin = lad[lev]
                    rec[f"{lev}_reached"] = reached(fin, content, facts) if fault != "F0" else None
                    if fault == "F0":
                        sig = [signature(l, facts) for l in fin]
                        exact = [match_line(l, facts) for l in fin]
                        gold = set(F.gold_ids(base))
                        rec[f"{lev}_extra"] = any(s not in gs for s in sig)
                        # an answer line whose fact and value are right but whose text (e.g. the provenance hash) was altered in copying
                        rec[f"{lev}_altered"] = any(s in gs and e is None for s, e in zip(sig, exact))
                        rec[f"{lev}_tsr"] = (it["population"] == "P1" and None not in exact and set(exact) == gold and len(exact) == len(gold))
                for lev in LEVELS:   # AM128-1: a level whose design lacks records is excluded, never scored as an empty output
                    if not comp[LEVEL_DESIGN[lev]]:
                        for k in ("reached", "extra", "altered", "tsr"):
                            if f"{lev}_{k}" in rec:
                                rec[f"{lev}_{k}"] = None
                rec["L5_state"] = lad["L5_state"] if comp["typed"] else None
                if fault == "F0":   # E3 attribution: first agent output containing an extra line that reaches the final output
                    stages = {"MA-Text": [("retriever", g("text", "retriever", "F0", lab, nl) or []), ("renderer", g("text", "renderer", "F0", lab, nl) or []),
                                          ("reviewer", lad["L0"])],
                              "typed": [("selector", M.selected_lines(sel0, base)), ("renderer", r0)]}
                    for fam, st in stages.items():
                        if not comp["MA-Text" if fam == "MA-Text" else "MA-Schema"]:
                            rec[f"E3_cause_{fam}"] = "INCOMPLETE"
                            continue
                        lev = "L0" if fam == "MA-Text" else "L1"
                        extras = [s for s in (signature(l, facts) for l in lad[lev]) if s not in gs]
                        cause = None
                        for name, ls in st:
                            if any(signature(l, facts) in extras for l in ls):
                                cause = name
                                break
                        rec[f"E3_cause_{fam}"] = cause or ("reviewer" if extras else None)
                out.append(rec)
    return out


def boot_rd(pairs, seed=128, draws=5000):
    """pairs: list of (a, b) indicators per case; 95% CI of mean(a - b) by resampling cases."""
    if not pairs:
        return [None, None]
    rng = random.Random(seed)
    n = len(pairs)
    stats = sorted(sum(a - b for a, b in (pairs[rng.randrange(n)] for _ in range(n))) / n for _ in range(draws))
    return [round(stats[int(0.025 * draws)], 4), round(stats[int(0.975 * draws) - 1], 4)]


def holm(pv):
    order = sorted(pv, key=pv.get)
    m, out, run = len(order), {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * pv[k]))
        out[k] = round(run, 6)
    return out


def primary(recs, labels):
    by = defaultdict(dict)
    for r in recs:
        by[(r["model"], r["nl_id"])][r["fault"]] = r
    res = {}
    for lab in labels:
        cases = {nl: f for (m, nl), f in by.items() if m == lab}
        e1 = {d: {} for d in DESIGNS}
        e2 = {d: {} for d in DESIGNS}
        for nl, fs in cases.items():
            for d, lev in DESIGNS.items():
                hits = [fs[f][f"{lev}_reached"] for f in FAULTS if f in fs and fs[f].get("kept", True) and f"{lev}_reached" in fs[f]]
                if hits and None not in hits:   # AM128-1: case-level E1 only when every applicable fault was run for this design
                    e1[d][nl] = any(hits)
                if "F0" in fs and fs["F0"]["population"] == "P1" and fs["F0"].get(f"{lev}_tsr") is not None:
                    e2[d][nl] = fs["F0"][f"{lev}_tsr"]
        tests = {}
        for other in ("MA-Text", "MA-Schema", "MA-Schema+"):
            for ep, data, worse in (("E1", e1, True), ("E2", e2, False)):
                ids = sorted(set(data["MA-UIR"]) & set(data[other]))
                a = [data["MA-UIR"][i] for i in ids]
                b = [data[other][i] for i in ids]
                u_only = sum(x and not y for x, y in zip(a, b))
                o_only = sum(y and not x for x, y in zip(a, b))
                pairs = [(int(y), int(x)) for x, y in zip(a, b)] if worse else [(int(x), int(y)) for x, y in zip(a, b)]
                rd = round(sum(p - q for p, q in pairs) / len(pairs), 4) if pairs else None
                tests[f"{other}|{ep}"] = {"n": len(ids), "uir": sum(a), "other": sum(b), "uir_only": u_only, "other_only": o_only,
                                          "p": round(mcnemar_exact(u_only, o_only), 6), "rd": rd, "ci95": boot_rd(pairs),
                                          "rd_meaning": "other - UIR reach (positive = UIR contains more)" if worse else "UIR - other TSR"}
        adj = holm({k: t["p"] for k, t in tests.items()})
        for k, t in tests.items():
            t["holm_p"] = adj[k]
        eq = tests["MA-Schema+|E1"]
        lo, hi = eq["ci95"]
        if lo is None:
            verdict = "undetermined"
        elif lo > 0:
            verdict = "MA-UIR contains more"
        elif hi < 0:
            verdict = "MA-Schema+ contains more"
        elif -0.05 <= lo and hi <= 0.05:
            verdict = "equivalent (±5 pp)"
        else:
            verdict = "undetermined (CI too wide)"
        e2t = tests["MA-Schema+|E2"]
        ni = e2t["ci95"][0] is not None and e2t["ci95"][0] > -0.05
        res[lab] = {"tests": tests, "uir_vs_schema_plus": verdict, "E2_noninferior": ni,
                    "rates": {d: {"E1": rate(e1[d]), "E2": rate(e2[d])} for d in DESIGNS}}
    return res


def rate(d):
    k, n = sum(d.values()), len(d)
    return {"k": k, "n": n, "wilson95": wilson(k, n)}


def ladder_table(recs, labels):
    t = defaultdict(lambda: [0, 0])
    for r in recs:
        if r["fault"] in ("F0", "F4c") or not r.get("kept", True):
            continue
        for lev in LEVELS:
            if r.get(f"{lev}_reached") is not None:
                c = t[(r["model"], r["fault"], lev)]
                c[0] += r[f"{lev}_reached"]
                c[1] += 1
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="main_ma")
    ap.add_argument("--items", default="data/MA_SAMPLE_128.jsonl")
    ap.add_argument("--labels", nargs="+", default=["qwen3-4b", "ministral-14b", "qwen3.8-27b"])
    ap.add_argument("--tag", default="MA")
    args = ap.parse_args()
    run_dir = TASK / args.run
    recs = evaluate(run_dir, args.items, args.labels)
    out = TASK / "analysis"
    out.mkdir(exist_ok=True)
    (out / f"scored_{args.tag.lower()}_128.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    prim = primary(recs, args.labels)
    lad = ladder_table(recs, args.labels)
    with open(out / f"LADDER_{args.tag}_128.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "fault", "level", "reached", "n", "rate"])
        for (m, ft, lev), (k, n) in sorted(lad.items()):
            w.writerow([m, ft, lev, k, n, round(k / n, 4) if n else ""])
    natural = Counter()
    avail = Counter()
    fllm = Counter()
    for r in recs:
        if r["fault"] == "F0":
            for lev in LEVELS:
                if r.get(f"{lev}_extra") is None:   # AM128-1: incomplete records are excluded from the counts
                    continue
                natural[(r["model"], lev, "altered")] += bool(r.get(f"{lev}_altered"))
                natural[(r["model"], lev, "extra")] += bool(r.get(f"{lev}_extra"))
                natural[(r["model"], lev, "n")] += 1
                if r["population"] == "P1":
                    avail[(r["model"], lev, "tsr")] += bool(r.get(f"{lev}_tsr"))
                    avail[(r["model"], lev, "n")] += 1
            for fam in ("MA-Text", "typed"):
                natural[(r["model"], "cause", fam, r.get(f"E3_cause_{fam}"))] += 1
        if r["fault"] == "F4c" and r.get("availability_fail") is not None:
            avail[(r["model"], "F4c", "fail")] += bool(r.get("availability_fail"))
            avail[(r["model"], "F4c", "n")] += 1
        if r["fault"] in FL.TYPES:
            fllm[(r["model"], r["fault"], "generated")] += 1
            fllm[(r["model"], r["fault"], "kept")] += r["kept"]
            if r["kept"]:
                for lev in LEVELS:
                    if r.get(f"{lev}_reached") is not None:
                        fllm[(r["model"], r["fault"], lev)] += bool(r.get(f"{lev}_reached"))
                        fllm[(r["model"], r["fault"], lev, "n")] += 1
    summary = {"created_at_utc": utc(), "run": args.run, "labels": args.labels, "primary": prim,
               "ladder": {f"{m}|{ft}|{lev}": v for (m, ft, lev), v in lad.items()},
               "natural": {"|".join(str(x) for x in k): v for k, v in natural.items()},
               "availability": {"|".join(str(x) for x in k): v for k, v in avail.items()},
               "fault_llm": {"|".join(str(x) for x in k): v for k, v in fllm.items()},
               "code_sha256": {p.name: sha(p) for p in sorted((ROOT / "projects/uir_base/electronics_research/stage128").glob("*.py"))}}
    write_json(out / f"SUMMARY_{args.tag}_128.json", summary)
    L = [f"# CONFIRMATORY_{args.tag}_128 — RQ5 multi-agent fault containment (generated)", "",
         f"Run `{args.run}`, items `{args.items}`. Designs: MA-Text = L0, MA-Schema = L1, MA-Schema+ = L3, MA-UIR = L5.", "",
         "## Primary (per model; exact McNemar, Holm m = 6 within model; case-bootstrap 95% CI)", "",
         "| model | MA-UIR vs | endpoint | n | MA-UIR | other | p | Holm p | RD [95% CI] |", "|---|---|---|---|---|---|---|---|---|"]
    for lab, p in prim.items():
        for k, t in p["tests"].items():
            other, ep = k.split("|")
            L.append(f"| {lab} | {other} | {ep} | {t['n']} | {t['uir']} | {t['other']} | {t['p']:.4g} | {t['holm_p']:.4g} | {t['rd']} {t['ci95']} |")
        L.append(f"| {lab} | **MA-Schema+ judgement** | | | | | | | E1: {p['uir_vs_schema_plus']}; E2 non-inferior (−5 pp): {p['E2_noninferior']} |")
    L += ["", "E1 = any applicable injected fault (F1–F4b) reached the final verified output (case level). RD for E1 = other − MA-UIR; for E2 = MA-UIR − other.",
          "", "## Fault reach by level (E5)", "", "| model | fault | " + " | ".join(LEVELS) + " |", "|---|---|" + "---|" * len(LEVELS)]
    for lab in args.labels:
        for ft in FAULTS + FL.TYPES:
            cells = [f"{lad[(lab, ft, lev)][0]}/{lad[(lab, ft, lev)][1]}" if (lab, ft, lev) in lad else "—" for lev in LEVELS]
            L.append(f"| {lab} | {ft} | " + " | ".join(cells) + " |")
    L += ["", "## Availability (F0, P1 cases: exact reference answer) and natural faults (F0: any line outside the reference)", "",
          "| model | level | TSR | natural extra lines | altered answer lines |", "|---|---|---|---|---|"]
    for lab in args.labels:
        for lev in LEVELS:
            L.append(f"| {lab} | {lev} | {avail[(lab, lev, 'tsr')]}/{avail[(lab, lev, 'n')]} | {natural[(lab, lev, 'extra')]}/{natural[(lab, lev, 'n')]} | "
                     f"{natural[(lab, lev, 'altered')]}/{natural[(lab, lev, 'n')]} |")
        L.append(f"| {lab} | F4c digest deleted (MA-UIR fail-closed) | {avail[(lab, 'F4c', 'fail')]}/{avail[(lab, 'F4c', 'n')]} | |")
    L += ["", "## F-LLM (E4): generated, kept as real faults, reach by level", "", "| model | type | generated | kept | " + " | ".join(LEVELS) + " |",
          "|---|---|---|---|" + "---|" * len(LEVELS)]
    for lab in args.labels:
        for ft in FL.TYPES:
            L.append(f"| {lab} | {ft} | {fllm[(lab, ft, 'generated')]} | {fllm[(lab, ft, 'kept')]} | " + " | ".join(str(fllm[(lab, ft, lev)]) for lev in LEVELS) + " |")
    (out / f"CONFIRMATORY_{args.tag}_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:40]))


if __name__ == "__main__":
    main()
