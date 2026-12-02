"""T190-7 (POST HOC): existing evidence on the structure burden, from recorded Task 127 outputs only (no model calls).

Tables (both ecosystems): (a) B2-NL (structured output) vs B1-NL (free answer): TSR and P1-core, frozen and lenient scorer;
(b) planner typed-shape violations (CLARIFY_SHAPE) on regular and hard strata; (c) hard strata by sub-stratum: clarification,
validator rejection, accepted and shown (forced-fit candidates), out-of-schema metric names invented by the planner;
(d) multi_metric requests that the planner tried to express as a longer-than-3-slot proposal (expression blocked by the schema).
Nothing here is a causal claim. Appended to analysis_127_posthoc/POSTHOC_127_SUPPLEMENT.md as section 7.
"""
import json
from collections import Counter, defaultdict

from uir_common import contract_s2 as s2

from ..stage126.conditions_nl import query_from, uir_from_proposal
from .common128 import TASK, TASK126, TASK127, read_jsonl, write_json

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
HARD = ("ambiguous_no_metric", "multi_metric", "unanswerable_field")
MARK = "## 7. Structure burden: existing evidence (T190-7, POST HOC)"


def tables():
    items = {i["nl_id"]: i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")}
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    out = {}
    for eco, run, summ, sens in (("cargo", "main_cargo", "SUMMARY_CARGO_127.json", "SENSITIVITY_B2_127.json"),
                                 ("pypi", "main_pypi", "SUMMARY_PYPI_127.json", "SENSITIVITY_B2_PYPI_127.json")):
        table = json.loads((TASK127 / "analysis" / summ).read_text())["table"]
        row = {(r["condition"], r["model"]): r for r in table}
        lenient = json.loads((TASK127 / "analysis" / sens).read_text())["results"]
        a = []
        for m in MODELS:
            b1, b2 = row[("B1-NL", m)], row[("B2-NL", m)]
            ln = lenient.get(f"B2-NL|{m}|lenient (post hoc)", {})
            a.append({"model": m, "n_P1": b1["TSR"]["n"], "B1_TSR": b1["TSR"]["k"], "B2_TSR_frozen": b2["TSR"]["k"],
                      "B2_TSR_lenient": ln.get("TSR"), "B1_P1core": b1["P1_core"]["k"], "B2_P1core_frozen": b2["P1_core"]["k"],
                      "B2_P1core_lenient": ln.get("P1_core")})
        shape = defaultdict(Counter)
        hard = defaultdict(Counter)
        invented = defaultdict(Counter)
        longer = Counter()
        for o in read_jsonl(TASK127 / run / "outcomes.jsonl"):
            if o["condition"] != "UIR-NL-1":
                continue
            it = items[o["nl_id"]]
            m, st = o["model"], it["stratum"]
            prop = o["output"]["proposal"]
            group = "hard" if st in HARD else "regular"
            shape[(m, group)]["n"] += 1
            q = query_from(prop) if prop else None
            if prop and q is None:
                shape[(m, group)]["CLARIFY_SHAPE"] += 1
                if isinstance(prop, list) and len(prop) == 3 and isinstance(prop[1], str) and prop[1].strip().lower() not in s2.METRICS:
                    invented[(m, st)][prop[1].strip().lower()] += 1
                if st == "multi_metric" and isinstance(prop, list) and len(prop) > 3:
                    longer[m] += 1
            if group == "hard":
                r = uir_from_proposal(prop, it, bases[it["base_id"]]) if prop else {"validator": "EMPTY", "shown": []}
                kind = ("empty (abstain)" if not prop else "shape violation" if r["validator"] == "CLARIFY_SHAPE" else
                        "validator rejection" if r["validator"] != "ACCEPT" else ("accepted, shown" if r["shown"] else "accepted, nothing shown"))
                hard[(m, st)][kind] += 1
                hard[(m, st)]["n"] += 1
        out[eco] = {"b2_vs_b1": a,
                    "shape": {f"{m}|{g}": dict(c) for (m, g), c in sorted(shape.items())},
                    "hard": {f"{m}|{s}": dict(c) for (m, s), c in sorted(hard.items())},
                    "invented_metrics": {f"{m}|{s}": dict(c) for (m, s), c in sorted(invented.items())},
                    "multi_metric_longer_than_3": dict(longer)}
    return out


def markdown(t):
    lines = [MARK, "", "Recorded Task 127 outputs only; POST HOC; no causal claim. Code: `stage128/posthoc127_structure.py`.", ""]
    for eco in ("cargo", "pypi"):
        d = t[eco]
        lines += [f"### {eco}", "", "(a) Structured (B2-NL) vs free answer (B1-NL). The lenient scorer mixes in scorer defects, so this is a "
                  "signal, not evidence.", "", "| model | P1 n | B1 TSR | B2 TSR frozen | B2 TSR lenient | B1 P1-core | B2 P1-core frozen | "
                  "B2 P1-core lenient |", "|---|---|---|---|---|---|---|---|"]
        lines += [f"| {r['model']} | {r['n_P1']} | {r['B1_TSR']} | {r['B2_TSR_frozen']} | {r['B2_TSR_lenient']} | {r['B1_P1core']} | "
                  f"{r['B2_P1core_frozen']} | {r['B2_P1core_lenient']} |" for r in d["b2_vs_b1"]]
        lines += ["", "(b) Planner typed-shape violations (UIR-NL-1, CLARIFY_SHAPE).", "", "| model | regular | hard |", "|---|---|---|"]
        for m in MODELS:
            r, h = d["shape"].get(f"{m}|regular", {}), d["shape"].get(f"{m}|hard", {})
            lines.append(f"| {m} | {r.get('CLARIFY_SHAPE', 0)}/{r.get('n', 0)} | {h.get('CLARIFY_SHAPE', 0)}/{h.get('n', 0)} |")
        lines += ["", "(c) Hard strata by sub-stratum (UIR-NL-1). \"accepted, shown\" = forced-fit candidates.", "",
                  "| model | stratum | n | empty (abstain) | shape violation | validator rejection | accepted, nothing shown | accepted, shown |",
                  "|---|---|---|---|---|---|---|---|"]
        for m in MODELS:
            for s in HARD:
                c = d["hard"].get(f"{m}|{s}", {})
                lines.append(f"| {m} | {s} | {c.get('n', 0)} | {c.get('empty (abstain)', 0)} | {c.get('shape violation', 0)} | "
                             f"{c.get('validator rejection', 0)} | {c.get('accepted, nothing shown', 0)} | {c.get('accepted, shown', 0)} |")
        inv = d["invented_metrics"]
        lines += ["", "(d) Out-of-schema metric names in planner proposals (shape violations): " +
                  ("; ".join(f"{k}: {v}" for k, v in inv.items()) if inv else "none") + ".",
                  "Multi-metric requests proposed as more than three slots (expression blocked by the 3-slot schema): " +
                  (", ".join(f"{m} {n}" for m, n in d["multi_metric_longer_than_3"].items()) or "none") + ".", ""]
    return "\n".join(lines) + "\n"


def main():
    t = tables()
    write_json(TASK / "analysis_127_posthoc/POSTHOC_127_STRUCTURE.json", t)
    p = TASK / "analysis_127_posthoc/POSTHOC_127_SUPPLEMENT.md"
    text = p.read_text(encoding="utf-8")
    if MARK in text:
        text = text[: text.index(MARK)].rstrip() + "\n"
    p.write_text(text.rstrip() + "\n\n" + markdown(t), encoding="utf-8")


if __name__ == "__main__":
    main()
