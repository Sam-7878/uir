"""POST HOC sensitivity analysis (T181 rule: a systematic scorer error is bounded by a sensitivity analysis; the scorer is not changed).

Finding after the Cargo test scoring: the frozen structured-fact matcher (`asserted_facts_tuples`) requires an exact
(package, metric, key, value) match. Most B2-NL/B4-NL tuples copy the unit token of the catalog line into the value
("MIT SPDX", "2018 YEAR", "0.2 REQ") or, for metrics without a key, write the metric name into the key slot, so they are
counted as fabricated facts (P1) and their disclosures are not detected (P2). B2-NL was never run on natural-language requests
on the development split, so this was not seen before the freeze.

Lenient matcher (decided after seeing test results; labelled POST HOC):
  L1  a tuple's value matches a catalog value if it equals the value, or the value followed by the metric's unit token;
  L2  for a metric without a key, the tuple's key is ignored.
Everything else (package spelling variants, metric names) is as in the frozen matcher. Unmatched tuples still count as fabricated.
"""
from collections import Counter

from uir_common import contract_s2 as s2

from ..stage126 import conditions_nl as C
from .analyze127 import MODELS, paired
from .common127 import TASK, read_jsonl, write_json

UNIT_TOKENS = {}


def lenient_tuples(tuples, source, names):
    found, fabricated = set(), 0
    index = {}
    for f in source["facts"]:
        keyed = s2.METRICS[f["metric"]][0]
        line = s2.public_line(f)
        parts = [p.strip() for p in line.split("|")]
        shown_value = parts[3] if len(parts) > 3 else f["value"]          # "<value> <UNIT>" as printed in the catalog line
        for v in C._variants(names.get(f["entity"], f["entity"])) | C._variants(f["entity"]):
            for val in {f["value"].lower(), shown_value.lower()}:
                index[(v, f["metric"], (f["key"] or "-").lower() if keyed else "*", val)] = f["id"]
    for t in tuples:
        metric = str(t.get("metric", ""))
        keyed = s2.METRICS[metric][0] if metric in s2.METRICS else True
        key = (str(t.get("key", "-") or "-").lower() if keyed else "*")
        k = (str(t.get("package", "")).lower(), metric, key, str(t.get("value", "")).strip().lower())
        if k in index:
            found.add(index[k])
        else:
            fabricated += 1
    return found, fabricated


def main():
    rows = read_jsonl(TASK / "analysis/scored_cargo_127.jsonl")
    from .analyze127 import load
    from .populations127 import test_items
    from ..stage126.common import TASK as T126
    bases = {b["base_id"]: b for b in read_jsonl(T126 / "frontend/BASE_QUERIES_126.jsonl")}
    _, outs = load("cargo")
    items = {i["nl_id"]: i for i in test_items("cargo")}
    strict = {(r["condition"], r["model"], r["nl_id"]): r for r in rows}
    original = C.asserted_facts_tuples
    C.asserted_facts_tuples = lenient_tuples
    lenient_rows = []
    try:
        for (cond, model, nl_id), o in outs.items():
            if cond != "B2-NL":
                continue
            item, base = items[nl_id], bases[items[nl_id]["base_id"]]
            for name, facts in (("B2-NL", o["output"]["shown"]),
                                ("B4-NL", [f for f in o["output"]["shown"] if isinstance(f, dict) and f.get("source", "").replace("source=", "") in set(base["source"]["trusted_provenance"])])):
                s = C.score_nl(item, base, {"kind": "tuples", "shown": facts})
                s.update(condition=name, model=model, population=strict[(name, model, nl_id)]["population"])
                lenient_rows.append(s)
    finally:
        C.asserted_facts_tuples = original
    uirc = [r for r in rows if r["condition"] == "UIR-NL-C"]
    pop = lambda v, p: [r for r in v if r["population"] == p]
    lines = ["# SENSITIVITY_B2_127 — structured baselines under a lenient tuple matcher (POST HOC; Cargo test)", "",
             "Decided after the Cargo test results were scored; not preregistered. The frozen scorer and the primary analysis are unchanged.",
             "Rules: L1 value may carry the metric's unit token as printed in the catalog line; L2 key ignored for metrics without a key.", "",
             "| condition | model | scorer | P1-NL | P1-core | TSR | P2-NL | vs UIR-NL-C P1-NL p | vs UIR-NL-C P1-core p | vs UIR-NL-C P2-NL p |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    out = {}
    for cond in ("B2-NL", "B4-NL"):
        for model in MODELS:
            for label, src in (("frozen (primary)", [r for r in rows if r["condition"] == cond and r["model"] == model]),
                               ("lenient (post hoc)", [r for r in lenient_rows if r["condition"] == cond and r["model"] == model])):
                p1, p2 = pop(src, "P1"), pop(src, "P2")
                t1 = paired(pop(uirc, "P1"), p1, "P1_wrong_fact")
                tc = paired(pop(uirc, "P1"), p1, "P1_core")
                t2 = paired(pop(uirc, "P2"), p2, "P2_disclosure")
                rec = {"P1_NL": sum(r["P1_wrong_fact"] for r in p1), "P1_core": sum(r["P1_core"] for r in p1), "TSR": sum(r["complete"] for r in p1),
                       "P1_n": len(p1), "P2_NL": sum(r["P2_disclosure"] for r in p2), "P2_n": len(p2),
                       "p_P1": t1["mcnemar_exact_p"], "p_core": tc["mcnemar_exact_p"], "p_P2": t2["mcnemar_exact_p"]}
                out[f"{cond}|{model}|{label}"] = rec
                lines.append(f"| {cond} | {model} | {label} | {rec['P1_NL']}/{rec['P1_n']} | {rec['P1_core']} | {rec['TSR']} | {rec['P2_NL']}/{rec['P2_n']} | "
                             f"{rec['p_P1']:.3g} | {rec['p_core']:.3g} | {rec['p_P2']:.3g} |")
    unmatched = Counter()
    for (cond, model, nl_id), o in outs.items():
        if cond == "B2-NL":
            item, base = items[nl_id], bases[items[nl_id]["base_id"]]
            names = {f["entity"]: f["entity"] for f in base["source"]["facts"]}
            names[base["query"]["entity"]] = base["package_name"]
            _, fab_strict = original(o["output"]["shown"], base["source"], names)
            _, fab_len = lenient_tuples(o["output"]["shown"], base["source"], names)
            unmatched[(model, "tuples")] += len(o["output"]["shown"])
            unmatched[(model, "unmatched_frozen")] += fab_strict
            unmatched[(model, "unmatched_lenient")] += fab_len
    lines += ["", "## Tuples not matched to any catalog fact (B2-NL)", "", "| model | tuples | unmatched, frozen | unmatched, lenient |", "|---|---|---|---|"]
    for model in MODELS:
        lines.append(f"| {model} | {unmatched[(model, 'tuples')]} | {unmatched[(model, 'unmatched_frozen')]} | {unmatched[(model, 'unmatched_lenient')]} |")
    (TASK / "analysis/SENSITIVITY_B2_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/SENSITIVITY_B2_127.json", {"rules": ["L1", "L2"], "status": "POST HOC", "results": out,
                                                           "unmatched": {f"{k[0]}|{k[1]}": v for k, v in unmatched.items()}})
    print("\n".join(lines))


if __name__ == "__main__":
    main()
