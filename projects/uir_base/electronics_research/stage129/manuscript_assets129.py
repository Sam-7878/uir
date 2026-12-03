"""T211/T218: generated manuscript text for Task 129 (numbers only from result files). Writes into papers/shared_science_129/.

T211 (this step): the review sentences (C1-C5, review 3.2 items 1-3) are applied to the Task 128 generated files copied into
shared_science_129. Each replacement is an exact sentence swap; a missing source sentence stops the script.
"""
import json
import re

from .common129 import ROOT, TASK, TASK128

OUT = ROOT / "projects/uir_base/papers/shared_science_129"
MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")


def swap(path, old, new):
    t = path.read_text(encoding="utf-8")
    if old not in t:
        if new in t:
            return
        raise SystemExit(f"sentence not found in {path.name}: {old[:80]}")
    path.write_text(t.replace(old, new), encoding="utf-8")


def t211():
    s = json.loads((TASK128 / "analysis/SUMMARY_MA_128.json").read_text())
    post = json.loads((TASK / "analysis/POSTHOC_128_FOR_129.json").read_text())
    e2 = post["e2_losses"]
    val = [x for x in e2 if not x["cause"].startswith("not a validator")]
    lex = [x for x in val if x["cause"].startswith("metric word")]
    nat = s["natural"]
    t = s["primary"]["qwen3-4b"]["tests"]["MA-Schema+|E2"]
    rq5 = OUT / "generated/results_rq5.tex"
    # C1 (review R1)
    swap(rq5, "Almost every lost answer was a correct query that the frozen slot check rejected.",
         f"About half of the lost answers ({len(lex)} of {len(val)} model--case pairs, from {len({x['nl_id'] for x in lex})} sentences) were "
         "correct queries that the frozen metric word list rejected; the rest were wrong planner queries that the validator correctly "
         "refused, while the schema design's later agents answered from the request text (post hoc).")
    # C4 (review R4)
    swap(rq5, f"For 4B the contract path answered more ({100 * t['rd']:+.1f} points). ",
         f"For 4B the contract path answered {t['uir'] - t['other']} more of {t['n']} (CI {100 * t['ci95'][0]:.1f} to {100 * t['ci95'][1]:.1f} "
         "points; not significant after Holm correction). ")
    # C3 (review R3)
    ex = ", ".join(f"{nat[f'{m}|L3|extra']} of {nat[f'{m}|L3|n']}" for m in MODELS)
    swap(rq5, "The 4B renderer changed copied lines",
         f"Without injected faults, the schema design with the same field checks still showed facts outside the reference answer in {ex} "
         "cases (4B, 14B, 27B); the query-bound path showed none. The check removes such lines by construction, but how often they occur "
         "was measured. The 4B renderer changed copied lines")
    # C2 (review R2)
    pop = post["matext_population"]
    swap(rq5, "MA-Text was stopped early by the truncation rule (fewer cases, see text).",
         "MA-Text was stopped early by the truncation rule (fewer cases, see text; for 4B and 27B only permitted cases, "
         f"{pop['qwen3-4b']['P1']} and {pop['qwen3.8-27b']['P1']}).")
    # C5 (review R7) and the gate sentence (review 3.2-3), POST HOC
    rq2 = OUT / "generated/results_rq2_rigidity.tex"
    g = post["gate"]
    stops = ", ".join(f"{g[f'{m}|regular']['gate stops (argmax not single)']}" for m in MODELS)
    caught = sorted(g[f"{m}|oos"]["gate stops (argmax not single)"] for m in MODELS)
    swap(rq2, "Allowing a list of up to three queries (S0) answered all 53 two-metric requests fully for every model, with no accepted wrong query.",
         "Allowing a list of up to three queries (S0) answered all 53 two-metric requests fully for every model, with no accepted wrong "
         "query; these requests come from the two two-metric templates of our set.")
    rq2.write_text(rq2.read_text(encoding="utf-8").rstrip() + "\n\n" +
                   r"\paragraph{The request-type choice as a gate (post hoc).} " +
                   f"Used alone as a gate in front of the current planner, the request-type choice would have stopped {stops} of 200 "
                   f"answerable requests (4B, 14B, 27B) while catching {caught[0]}--{caught[-1]} of 120 out-of-schema requests (post hoc).\n",
                   encoding="utf-8")
    disc = OUT / "discussion.tex"
    swap(disc, "A query list resolved the two-metric requests that the current schema calls ambiguous.",
         "A query list resolved the two-metric requests that the current schema calls ambiguous, in the two two-metric templates of our set.")


def main():
    t211()


if __name__ == "__main__":
    main()
