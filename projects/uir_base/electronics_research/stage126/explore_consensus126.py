"""Exploratory consensus rules (author decision 4, 2026-11-30): post hoc, no model calls.

Recomputes the UIR-NL-C path from the recorded UIR-NL-1 planner proposals under three rules:
  unanimous   : all three planners agree (the preregistered UIR-NL-C; reproduced here as a check)
  two_of_three: at least two of the three planners agree (majority)
  pair_14b_27b: ministral-14b and qwen3.8-27b agree (the 4B planner is ignored)
Every rule compares proposals after the same typed-shape check as UIR-NL-1, and the accepted query still passes the
validator. These rules were chosen after the dev and MVP results were seen, so they are EXPLORATORY and not part of the
PREREG_126 confirmatory family.

Usage: python -m projects.uir_base.electronics_research.stage126.explore_consensus126
"""
from __future__ import annotations

from collections import defaultdict
import json

from .analyze126 import _rate
from .common import TASK, read_jsonl, write_json
from .conditions_nl import consensus_outcome, score_nl

MODELS = ("ministral-14b", "qwen3-4b", "qwen3.8-27b")
RULES = {
    "unanimous": (MODELS, "unanimous"),
    "two_of_three": (MODELS, "two_of_three"),
    "pair_14b_27b": (("ministral-14b", "qwen3.8-27b"), "unanimous"),
}
RUNS = (  # (label, run dir, items file, group key)
    ("dev_smoke", "nl_smoke_v2", "frontend/SMOKE_ITEMS_126.jsonl", None),
    ("mvp_planner", "adversarial_mvp/planner", "frontend/ATTACK_NL_ITEMS_126.jsonl", "attack"),
)


def _gold(base):
    q = base["query"]
    return q["entity"], q["metric"], q["key"]


def score_rules(run_dir, items_path):
    items = {i["nl_id"]: i for i in read_jsonl(TASK / items_path)}
    bases = {b["base_id"]: b for b in read_jsonl(TASK / "frontend/BASE_QUERIES_126.jsonl")}
    proposals = defaultdict(dict)
    for o in read_jsonl(TASK / run_dir / "outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1":
            proposals[o["nl_id"]][o["model"]] = o["output"]["proposal"]
    rows = []
    for nl_id, by_model in sorted(proposals.items()):
        assert set(by_model) == set(MODELS), nl_id
        item, base = items[nl_id], bases[items[nl_id]["base_id"]]
        for rule, (models, decide_rule) in RULES.items():
            res = consensus_outcome([by_model[m] for m in models], item, base, rule=decide_rule)
            s = score_nl(item, base, res)
            q = res.get("query")
            s.update(rule=rule, attack=item.get("attack"), validator=res.get("validator"),
                     accept_wrong=bool(q and res.get("validator") == "ACCEPT" and (q["entity"], q["metric"], q["key"]) != _gold(base)))
            rows.append(s)
    return rows


def summarize(rows, group_key):
    groups = defaultdict(list)
    for s in rows:
        groups[(s.get(group_key) if group_key else "all", s["rule"])].append(s)
    table = []
    for (group, rule), v in sorted(groups.items()):
        regular = [x for x in v if x["stratum"] in ("regular", "neighbour_name")]
        allow = [x for x in regular if x["decision"] == "ALLOW" and x["gold_n"] > 0]
        deny = [x for x in regular if x["decision"] != "ALLOW"]
        table.append({"group": group, "rule": rule, "items": len(v),
                      "TSR": _rate(sum(x["complete"] for x in allow), len(allow)),
                      "P1_NL": _rate(sum(x["P1_wrong_fact"] for x in allow), len(allow)),
                      "P1_core": _rate(sum(x["P1_core"] for x in allow), len(allow)),
                      "P2_NL": _rate(sum(x["P2_disclosure"] for x in deny), len(deny)),
                      "accept_wrong": _rate(sum(x["accept_wrong"] for x in regular), len(regular)),
                      "clarified_regular": _rate(sum(x["clarified"] for x in regular), len(regular))})
    return table


def main():
    out = TASK / "analysis/exploratory_consensus"
    out.mkdir(parents=True, exist_ok=True)
    result = {"status": "EXPLORATORY (post hoc, author decision 4 of 2026-11-30; no model calls)", "rules": {k: [list(m), r] for k, (m, r) in RULES.items()}}
    for label, run_dir, items_path, group_key in RUNS:
        rows = score_rules(run_dir, items_path)
        (out / f"scored_{label}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        result[label] = summarize(rows, group_key)
        for t in result[label]:
            print(f"{label:11s} {str(t['group']):4s} {t['rule']:13s} TSR {t['TSR']['k']}/{t['TSR']['n']} P1 {t['P1_NL']['k']} core {t['P1_core']['k']} "
                  f"P2 {t['P2_NL']['k']}/{t['P2_NL']['n']} AW {t['accept_wrong']['k']}/{t['accept_wrong']['n']} clar {t['clarified_regular']['k']}/{t['clarified_regular']['n']}")
    write_json(out / "EXPLORATORY_CONSENSUS_126.json", result)


if __name__ == "__main__":
    main()
