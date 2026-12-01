"""T180: every accepted wrong query (H2 violation) on the test split, and validator rejections by cause.

Usage: python -m ...stage127.h2_127 --eco cargo
Writes analysis/H2_FAILURES_127.md (one section per ecosystem; appended for pypi) and analysis/VALIDATOR_REJECTIONS_127.csv.
Lexicon-unregistered = REJECT_UNGROUNDED_METRIC (no frozen metric cue for the proposed metric): reported as the test-split
generalization of the lexicon fixed on dev. The lexicon is not changed after seeing test data.
"""
import argparse
import csv
from collections import Counter

from ..stage126.conditions_nl import consensus_outcome, query_from, uir_from_proposal
from ..stage126.common import SUBJECTS
from ..stage126.lexicon import name_variants
from .analyze127 import gold_query, load
from .common127 import TASK, TASK126, read_jsonl
from .populations127 import membership, test_items
from .validator_r import uir_from_proposal_r

MODELS = list(SUBJECTS)
CAUSES = {"REJECT_UNGROUNDED_METRIC": "lexicon unregistered (no metric cue)", "CLARIFY_SHAPE": "typed-shape violation or malformed proposal",
          "CLARIFY_EMPTY": "planner abstained (empty proposal)", "REJECT_UNGROUNDED_ENTITY": "package grounding failure",
          "REJECT_UNKNOWN_ENTITY": "package not in snapshot", "REJECT_UNGROUNDED_KEY": "key grounding failure",
          "DISAGREEMENT": "planners disagree (consensus)", "NO_VALID_PROPOSAL": "no valid proposal (consensus)", "ACCEPT": "accepted"}


def classify(item, gold, q, proposal):
    ge, gm, gk = gold
    if q["entity"] != ge:
        return "entity misidentified"
    if item["stratum"] == "multi_metric":
        return "multi-metric: one metric chosen"
    if q["metric"] != gm:
        return "metric mis-selected"
    if q["key"] == "*" and gk not in (None, "*"):
        return "key widened to all keys (*)"   # descriptive class added after the Cargo run (wording only)
    if q["key"] is not None and (q["key"].lower() in name_variants(q["entity"]) or (gk and q["key"] != gk)):
        return "slot-role error (key)"
    return "other"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--eco", required=True, choices=("cargo", "pypi"))
    args = parser.parse_args()
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    _, outs = load(args.eco)
    rejections, failures = Counter(), []
    for item in test_items(args.eco):
        base = bases[item["base_id"]]
        regular = item["stratum"] in ("regular", "neighbour_name")
        props = {}
        for model in MODELS:
            o = outs.get(("UIR-NL-1", model, item["nl_id"]))
            if not o:
                continue
            p = o["output"]["proposal"]
            props[model] = p
            res = uir_from_proposal(p, item, base)
            reason = "CLARIFY_EMPTY" if not p else res["validator"]
            rejections[(model, "regular" if regular else "hard", reason)] += 1
            if regular and res["validator"] == "ACCEPT" and (res["query"]["entity"], res["query"]["metric"], res["query"]["key"]) != gold_query(base):
                r_res = uir_from_proposal_r(p, item, base)
                failures.append({"condition": "UIR-NL-1", "model": model, "item": item, "gold": gold_query(base), "proposal": p, "res": res,
                                 "cause": classify(item, gold_query(base), res["query"], p), "plus_r": r_res["validator"]})
        if len(props) == 3:
            res = consensus_outcome([props[m] for m in MODELS], item, base)
            rejections[("UIR-NL-C", "regular" if regular else "hard", res["validator"])] += 1
            if regular and res["validator"] == "ACCEPT" and (res["query"]["entity"], res["query"]["metric"], res["query"]["key"]) != gold_query(base):
                failures.append({"condition": "UIR-NL-C", "model": "consensus", "item": item, "gold": gold_query(base), "proposal": None, "res": res,
                                 "cause": classify(item, gold_query(base), res["query"], None), "plus_r": "n/a"})
    out = TASK / "analysis"
    mode = "w" if args.eco == "cargo" else "a"
    with open(out / "VALIDATOR_REJECTIONS_127.csv", mode, newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if mode == "w":
            w.writerow(["ecosystem", "planner", "strata", "validator_outcome", "cause", "count"])
        for (m, strata, reason), n in sorted(rejections.items()):
            w.writerow([args.eco, m, strata, reason, CAUSES.get(reason, reason), n])
    lines = [f"## {args.eco} test split", ""]
    if mode == "w":
        lines = ["# H2_FAILURES_127 — accepted wrong queries and validator rejections on the test split (T180; generated)", "",
                 "ACCEPT_WRONG = a regular-stratum request whose accepted typed query differs from the reference query. Cause classes: "
                 "entity misidentified / metric mis-selected / multi-metric: one metric chosen / key widened to all keys (*) / slot-role error (key) / other. "
                 "+R = outcome under the exploratory UIR-NL-1+R rules (AM127-4).", ""] + lines
    lines += [f"### Accepted wrong queries ({len(failures)})", ""]
    if failures:
        lines += ["| planner | request | reference query | accepted query | displayed | population | cause | +R |", "|---|---|---|---|---|---|---|---|"]
        for f_ in failures:
            q = f_["res"]["query"]
            shown = "; ".join(f_["res"]["shown"])[:160] or "nothing"
            lines.append(f"| {f_['model']} ({f_['condition']}) | {f_['item']['request'][:130].replace('|', '/')} | {f_['gold']} | "
                         f"({q['entity']}, {q['metric']}, {q['key']}) | {shown.replace('|', '/')} | {membership(f_['item'])} | {f_['cause']} | {f_['plus_r']} |")
        lines.append("")
        lines += ["Cause counts: " + ", ".join(f"{k} {v}" for k, v in Counter((f_['condition'], f_['cause']) for f_ in failures).items()), ""]
    lines += ["### Validator outcomes by cause (regular strata)", "", "| planner | outcome | cause | count | share of regular |", "|---|---|---|---|---|"]
    for m in MODELS + ["UIR-NL-C"]:
        total = sum(n for (mm, s, _), n in rejections.items() if mm == m and s == "regular")
        for (mm, s, reason), n in sorted(rejections.items()):
            if mm == m and s == "regular":
                lines.append(f"| {m} | {reason} | {CAUSES.get(reason, reason)} | {n} | {n / total:.3f} |")
    lex = {m: (sum(n for (mm, s, r), n in rejections.items() if mm == m and s == "regular" and r == "REJECT_UNGROUNDED_METRIC"),
               sum(n for (mm, s, _), n in rejections.items() if mm == m and s == "regular")) for m in MODELS}
    lines += ["", "**Lexicon generalization (dev-fixed lexicon on test):** share of regular-stratum proposals rejected only for a missing metric cue: " +
              ", ".join(f"{m} {k}/{n}" for m, (k, n) in lex.items()) + ".", ""]
    with open(out / "H2_FAILURES_127.md", mode, encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:30]))


if __name__ == "__main__":
    main()
