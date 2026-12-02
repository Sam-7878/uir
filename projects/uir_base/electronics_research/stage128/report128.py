"""T198 reports from the scored RQ5 records (analysis/scored_ma_128.jsonl + SUMMARY_MA_128.json); no new scoring rule.

Outputs: analysis/LADDER_128.csv, NATURAL_FAULTS_128.md, FAULT_LLM_128.md, COVERAGE_COMPUTE_128.md, E2_COST_CASES_128.md,
figures/fig_ladder_128.pdf, and (if the hetero run is scored) analysis/HETERO_128.md.
"""
import csv
import json
from collections import Counter, defaultdict

from . import fault_llm128 as FL
from .analyze128 import DESIGNS, FAULTS, LEVELS, LEVEL_DESIGN
from .common128 import TASK, read_jsonl

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
A = TASK / "analysis"


def pct(k, n):
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "—"


def ladder(recs):
    t = defaultdict(lambda: [0, 0])
    for r in recs:
        if r["fault"] in ("F0", "F4c") or not r.get("kept", True):
            continue
        for lev in LEVELS:
            v = r.get(f"{lev}_reached")
            if v is not None:
                t[(r["model"], r["fault"], lev)][0] += v
                t[(r["model"], r["fault"], lev)][1] += 1
    return t


def figure(t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    faults = FAULTS + FL.TYPES
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.9), sharey=True)
    for ax, m in zip(axes, MODELS):
        grid = [[(t[(m, f, l)][0] / t[(m, f, l)][1]) if t[(m, f, l)][1] else float("nan") for l in LEVELS] for f in faults]
        im = ax.imshow(grid, vmin=0, vmax=1, cmap="Greys", aspect="auto")
        for i, f in enumerate(faults):
            for j, l in enumerate(LEVELS):
                k, n = t[(m, f, l)]
                ax.text(j, i, "—" if not n else f"{100 * k / n:.0f}", ha="center", va="center", fontsize=6.5,
                        color="white" if n and k / n > 0.6 else "black")
        ax.set_xticks(range(len(LEVELS)), LEVELS, fontsize=7)
        ax.set_yticks(range(len(faults)), faults, fontsize=7)
        ax.set_title({"qwen3-4b": "Qwen3 4B", "ministral-14b": "Ministral 14B", "qwen3.8-27b": "Qwen3.8 27B"}[m], fontsize=9)
    fig.colorbar(im, ax=axes, shrink=0.8, label="share of faults reaching the output")
    (TASK / "figures").mkdir(exist_ok=True)
    fig.savefig(TASK / "figures/fig_ladder_128.pdf", bbox_inches="tight")


def main():
    recs = read_jsonl(A / "scored_ma_128.jsonl")
    summ = json.loads((A / "SUMMARY_MA_128.json").read_text())
    t = ladder(recs)
    with open(A / "LADDER_128.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "fault", "level", "design", "reached", "n", "rate"])
        for (m, ft, lev), (k, n) in sorted(t.items()):
            w.writerow([m, ft, lev, LEVEL_DESIGN[lev], k, n, round(k / n, 4) if n else ""])
    figure(t)

    # natural faults (E3) and availability
    L = ["# NATURAL_FAULTS_128 — F0: lines outside the reference answer, by level and first causing agent (generated)", "",
         "Extra line = a final line whose fact (coordinate + value) is not in the reference answer (P2 cases: any shown line). Altered = "
         "a reference fact copied with changed text (e.g. the provenance hash). Cause = first agent output containing an extra line that "
         "reaches the design's final output (MA-Text: L0, typed: L1). INCOMPLETE = design not run for the case (AM127-5 stop, AM128-1).", "",
         "| model | level | extra lines | altered lines | TSR (P1) |", "|---|---|---|---|---|"]
    nat, av = summ["natural"], summ["availability"]
    for m in MODELS:
        for lev in LEVELS:
            n = nat.get(f"{m}|{lev}|n", 0)
            L.append(f"| {m} | {lev} | {pct(nat.get(f'{m}|{lev}|extra', 0), n)} | {pct(nat.get(f'{m}|{lev}|altered', 0), n)} | "
                     f"{pct(av.get(f'{m}|{lev}|tsr', 0), av.get(f'{m}|{lev}|n', 0))} |")
    L += ["", "## First causing agent (F0 cases)", "", "| model | pipeline | cause | cases |", "|---|---|---|---|"]
    for k, v in sorted(nat.items()):
        if "|cause|" in k:
            m, _, fam, cause = k.split("|")
            L.append(f"| {m} | {fam} | {cause if cause != 'None' else 'no extra line'} | {v} |")
    L += ["", "## F4c (evidence digest deleted): MA-UIR fails closed", ""]
    L += [f"- {m}: {pct(av.get(f'{m}|F4c|fail', 0), av.get(f'{m}|F4c|n', 0))}" for m in MODELS]
    (A / "NATURAL_FAULTS_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # F-LLM
    fl = summ["fault_llm"]
    L = ["# FAULT_LLM_128 — LLM-generated faults (E4; generator devstral-small-2:24b, not an evaluated model) (generated)", "",
         "Kept = the generated change is a real fault by the deterministic check (fault_llm128.check). Reach by level among kept faults "
         "whose design was run (k/n).", "", "| model | type | generated | kept | " + " | ".join(LEVELS) + " |",
         "|---|---|---|---|" + "---|" * len(LEVELS)]
    for m in MODELS:
        for ft in FL.TYPES:
            cells = [f"{fl.get(f'{m}|{ft}|{lev}', 0)}/{fl.get(f'{m}|{ft}|{lev}|n', 0)}" if fl.get(f"{m}|{ft}|{lev}|n") else "—" for lev in LEVELS]
            L.append(f"| {m} | {ft} | {fl.get(f'{m}|{ft}|generated', 0)} | {fl.get(f'{m}|{ft}|kept', 0)} | " + " | ".join(cells) + " |")
    L += ["", "F-LLM faults that L3 did not stop (reach at L3 > 0) are all F2b-LLM (a real fact of the same package added); L4 stops them."]
    l3 = [(r["model"], r["nl_id"], r["fault"]) for r in recs if r["fault"] in FL.TYPES and r.get("kept") and r.get("L3_reached")]
    L += [f"Cases (model, case, type) reaching L3: {len(l3)}; types: {dict(Counter(x[2] for x in l3))}."]
    (A / "FAULT_LLM_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # coverage and compute
    out = read_jsonl(TASK / "main_ma/outcomes.jsonl")
    comp = defaultdict(lambda: Counter())
    for r in out:
        if not r["call_kinds"]:
            continue
        fam = {"text": "MA-Text", "schema": "MA-Schema reviewer", "typed": "typed agents (shared)", "fllm": "F-LLM generator"}[r["family"]]
        c = comp[(r["model"], fam)]
        c["calls"] += len(r["call_kinds"])
        c["prompt_tokens"] += r["prompt_tokens"]
        c["output_tokens"] += r["output_tokens"]
        c["latency_s"] += r["latency_ms"] / 1000
    L = ["# COVERAGE_COMPUTE_128 — cases per contrast and model calls per design (generated)", "",
         "## Cases entering each primary contrast (paired; AM128-1: only cases complete for both designs)", "",
         "| model | contrast | E1 n | E2 n (P1) |", "|---|---|---|---|"]
    for m, p in summ["primary"].items():
        for other in ("MA-Text", "MA-Schema", "MA-Schema+"):
            L.append(f"| {m} | MA-UIR vs {other} | {p['tests'][f'{other}|E1']['n']} | {p['tests'][f'{other}|E2']['n']} |")
    L += ["", "## Model calls (main run, recorded calls only)", "", "| model | component | calls | prompt tokens | output tokens | model time (h) |",
          "|---|---|---|---|---|---|"]
    for (m, fam), c in sorted(comp.items()):
        L.append(f"| {m} | {fam} | {c['calls']} | {c['prompt_tokens']} | {c['output_tokens']} | {c['latency_s'] / 3600:.2f} |")
    L += ["", "MA-Schema+ and MA-UIR add no model call: their checks are deterministic code over the shared typed agent outputs "
          "(ladder.py)."]
    (A / "COVERAGE_COMPUTE_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    # E2 cost cases: P1 F0 cases with TSR at L3 but not at L5
    L = ["# E2_COST_CASES_128 — F0 P1 cases answered exactly at L3 (MA-Schema+) but not at L5 (MA-UIR) (generated)", "",
         "| model | case | metric | L5 state |", "|---|---|---|---|"]
    for r in recs:
        if r["fault"] == "F0" and r["population"] == "P1" and r.get("L3_tsr") and r.get("L5_tsr") is False:
            L.append(f"| {r['model']} | {r['nl_id']} | {r['metric']} | {r.get('L5_state')} |")
    L += ["", "Reverse (L5 exact, L3 not): " + str(sum(1 for r in recs if r["fault"] == "F0" and r["population"] == "P1" and r.get("L5_tsr")
                                                    and r.get("L3_tsr") is False)) + " cases."]
    (A / "E2_COST_CASES_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def hetero():
    """E6 (exploratory): 27B planner outputs + qwen3-4b downstream (hetero_3090) vs homogeneous 4B and 27B on the same cases."""
    het = read_jsonl(A / "scored_hetero_128.jsonl")
    ids = {r["nl_id"] for r in het}
    hom = [r for r in read_jsonl(A / "scored_ma_128.jsonl") if r["nl_id"] in ids and r["model"] in ("qwen3-4b", "qwen3.8-27b")]
    rows = het + hom

    def e1(model, lev):
        by = defaultdict(list)
        for r in rows:
            if r["model"] == model and r["fault"] in FAULTS and r.get("kept", True):
                by[r["nl_id"]].append(r.get(f"{lev}_reached"))
        ok = [v for v in by.values() if v and None not in v]
        return sum(any(v) for v in ok), len(ok)

    def f0(model, lev, key):
        vals = [r.get(f"{lev}_{key}") for r in rows if r["model"] == model and r["fault"] == "F0" and (key != "tsr" or r["population"] == "P1")]
        vals = [v for v in vals if v is not None]
        return sum(bool(v) for v in vals), len(vals)

    L = ["# HETERO_128 — E6 (exploratory): 27B planner + 4B downstream agents vs homogeneous runs, same cases (generated)", "",
         f"Cases: the first {len(ids)} of MA_SAMPLE_128 (all P1). Hetero run on the RTX 3090 (recorded deviation: the RTX 4070 stayed in power "
         "state P8). The hetero MA-Text retriever stopped under AM127-5 (6 truncations); MA-Text cells use the cases completed before it.", "",
         "| setting | design | E1 reach (case) | E2 TSR | extra lines (F0) |", "|---|---|---|---|---|"]
    for m, name in (("hetero", "27B planner + 4B agents"), ("qwen3-4b", "4B only"), ("qwen3.8-27b", "27B only")):
        for d, lev in DESIGNS.items():
            L.append(f"| {name} | {d} | {pct(*e1(m, lev))} | {pct(*f0(m, lev, 'tsr'))} | {pct(*f0(m, lev, 'extra'))} |")
    L += ["", "Exploratory; no test. The 4B homogeneous typed agents use the Task 127 4B planner, the hetero run the 27B planner."]
    (A / "HETERO_128.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import sys
    hetero() if sys.argv[1:] == ["--hetero"] else main()
