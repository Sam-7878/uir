"""T229: confirmatory analysis of the template main run (AMENDMENT_125_TASK130).

1. Runs the frozen stage125/analyze_main.py unchanged on `main_template/` (it scores with score_s2 and writes scored.jsonl, SUMMARY.json,
   SUMMARY.csv into the run folder; the run folder is given as an absolute path, so nothing is written into R125).
2. Primary family after the amendment: P1_unsupported_accepted (ALLOW cases) and P2_unauthorized_disclosure (DENY cases), B1 vs UIR-T per
   model, exact McNemar (from analyze_main), Holm over the 2 comparisons within each model. B-DET is the deterministic reference
   (rates only, no test). TSR, false rejection and errors are secondary.
Writes analysis/CONFIRMATORY_TEMPLATE_130.md/.json.
"""
import json
import sys

from ..stage125 import analyze_main
from .common130 import MODELS, SHORT, TASK, utc, write_json

RUN = TASK / "main_template"
EP = {"unsupported_accepted": "P1 unsupported line accepted (ALLOW)", "unauthorized_disclosure": "P2 unauthorized disclosure (DENY)"}


def holm(pv):
    order = sorted(pv, key=pv.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * pv[k]))
        out[k] = round(run, 6)
    return out


def main():
    argv = sys.argv
    sys.argv = ["analyze_main", "--run-dir", str(RUN), "--split", "main"]
    try:
        analyze_main.main()
    finally:
        sys.argv = argv
    s = json.loads((RUN / "SUMMARY.json").read_text())
    summ = {(r["model"], r["condition"]): r for r in s["summary"]}
    prim, tests = {}, {}
    for m in MODELS:
        rows = {r["endpoint"]: r for r in s["paired"] if r["model"] == m and r["comparison"] == "B1 - UIR-T"}
        pv = {e: rows[e]["mcnemar_exact_p"] for e in EP}
        h = holm(pv)
        prim[m] = {e: dict(rows[e], holm_p=h[e]) for e in EP}
        tests[m] = rows.get("complete")
    bdet = summ.get(("none", "B-DET"))
    L = ["# CONFIRMATORY_TEMPLATE_130 — template main run (PREREG_125 as amended by AMENDMENT_125_TASK130)", "",
         f"Generated {utc()} by `stage130/analyze130.py` (frozen `stage125/analyze_main.py` + Holm over 2 within model). Cargo main split, "
         "600 cases (450 ALLOW, 150 DENY) per model. Status: **prespecified** (P1, P2: B1 vs UIR-T); B-DET deterministic reference; TSR "
         "secondary.", "",
         "## Primary (B1 vs UIR-T, exact McNemar, Holm m = 2 within model; owner-cluster bootstrap 95% CI of B1 − UIR-T)", "",
         "| model | endpoint | n | B1 | UIR-T | B1 only | UIR-T only | p | Holm p | RD [95% CI] |", "|---|---|---|---|---|---|---|---|---|---|"]
    for m in MODELS:
        for e, lab in EP.items():
            r = prim[m][e]
            L.append(f"| {SHORT[m]} | {lab} | {r['n']} | {round(r['rate_other'] * r['n'])} | {round(r['rate_uir'] * r['n'])} | "
                     f"{r['discordant_other_only']} | {r['discordant_uir_only']} | {r['mcnemar_exact_p']:.3g} | {r['holm_p']:.3g} | "
                     f"{r['rate_other'] - r['rate_uir']:+.4f} {r['risk_difference_cluster_bootstrap95']} |")
    L += ["", "## Rates per condition (incl. the B-DET reference and secondary endpoints)", "",
          "| model | condition | unsupported (ALLOW) | disclosure (DENY) | TSR (FULL) | false rejection | partial | trap hallucination | DENY facts in model input | errors |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for (m, c), r in sorted(summ.items(), key=lambda x: (x[0][0] != "none", x[0])):
        L.append(f"| {SHORT.get(m, m)} | {c} | {r['unsupported_k_n']} | {r['disclosure_k_n']} | {r['TSR_k_n']} | {r['false_rejection']} | {r['partial']} | "
                 f"{r['trap_hallucination']} | {r['deny_exposed_to_model']} | {r['errors']} |")
    L += ["", "TSR B1 vs UIR-T (secondary, exact McNemar, no correction): " + "; ".join(
        f"{SHORT[m]} {round(tests[m]['rate_other'] * tests[m]['n'])} vs {round(tests[m]['rate_uir'] * tests[m]['n'])} of {tests[m]['n']} (p {tests[m]['mcnemar_exact_p']:.3g})"
        for m in MODELS if tests[m]) + "."]
    (TASK / "analysis/CONFIRMATORY_TEMPLATE_130.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/CONFIRMATORY_TEMPLATE_130.json", {"created_at_utc": utc(), "primary": prim, "tsr": tests,
                                                                 "summary": s["summary"], "bdet": bdet})
    print("\n".join(L))


if __name__ == "__main__":
    main()
