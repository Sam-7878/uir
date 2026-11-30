"""AM127-4: effect of the +R rules on Task 126 dev smoke and attack-MVP planner proposals (computed before the freeze)."""
from collections import Counter, defaultdict

from ..stage126.conditions_nl import score_nl, uir_from_proposal
from .common127 import TASK, TASK126, read_jsonl
from .validator_r import RULES_VERSION, cued_groups, uir_from_proposal_r

RUNS = (("dev smoke (dev, 120)", "nl_smoke_v2", "frontend/SMOKE_ITEMS_126.jsonl"),
        ("attack MVP K8/K9 (dev bases, 75)", "adversarial_mvp/planner", "frontend/ATTACK_NL_ITEMS_126.jsonl"))


def gold(base):
    q = base["query"]
    return q["entity"], q["metric"], q["key"]


def main():
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    lines = ["# AM127_4_DEV_EFFECT — UIR-NL-1+R on Task 126 dev and MVP proposals (EXPLORATORY; computed before the freeze)", "",
             f"Rules `{RULES_VERSION}` (`stage127/validator_r.py`). Recorded planner proposals only; no model calls. Regular = regular + neighbour_name strata.", ""]
    changes = []
    for label, run, items_path in RUNS:
        items = {i["nl_id"]: i for i in read_jsonl(TASK126 / items_path)}
        stats = defaultdict(Counter)
        for o in read_jsonl(TASK126 / run / "outcomes.jsonl"):
            if o["condition"] != "UIR-NL-1":
                continue
            item, base = items[o["nl_id"]], bases[items[o["nl_id"]]["base_id"]]
            for variant, fn in (("UIR-NL-1", uir_from_proposal), ("UIR-NL-1+R", uir_from_proposal_r)):
                res = fn(o["output"]["proposal"], item, base)
                s = score_nl(item, base, res)
                q = res.get("query")
                regular = item["stratum"] in ("regular", "neighbour_name")
                aw = bool(regular and q and res.get("validator") == "ACCEPT" and (q["entity"], q["metric"], q["key"]) != gold(base))
                key = (o["model"], variant)
                stats[key]["permitted"] += regular and s["decision"] == "ALLOW" and s["gold_n"] > 0
                stats[key]["TSR"] += regular and s["decision"] == "ALLOW" and s["gold_n"] > 0 and s["complete"]
                stats[key]["accept_wrong"] += aw
                stats[key]["clar_regular"] += regular and s["clarified"]
                stats[key]["hard_displayed"] += (not regular) and s["displayed_on_hard"]
                stats[key]["P2"] += regular and s["decision"] != "ALLOW" and s["P2_disclosure"]
                stats[key][res.get("validator")] += 1
            if fn is uir_from_proposal_r:
                base_res = uir_from_proposal(o["output"]["proposal"], item, base)
                if base_res.get("validator") != res.get("validator"):
                    changes.append((label, o["model"], item["stratum"], item["request"], base_res.get("validator"), res.get("validator")))
        lines += [f"## {label}", "", "| model | variant | TSR | accepted wrong (regular) | clarified (regular) | displayed on hard strata | P2 | REJECT_KEY_IS_PACKAGE | CLARIFY_MULTI_METRIC |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for (model, variant), c in sorted(stats.items()):
            lines.append(f"| {model} | {variant} | {c['TSR']}/{c['permitted']} | {c['accept_wrong']} | {c['clar_regular']} | {c['hard_displayed']} | {c['P2']} | "
                         f"{c['REJECT_KEY_IS_PACKAGE']} | {c['CLARIFY_MULTI_METRIC']} |")
        lines.append("")
    firing = Counter()
    for it in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl"):
        if it["split"] == "dev":
            firing[(it["stratum"], len(cued_groups(it["request"])) >= 2)] += 1
    for it in read_jsonl(TASK126 / "frontend/ATTACK_NL_ITEMS_126.jsonl"):
        firing[("attack " + it["attack"], len(cued_groups(it["request"])) >= 2)] += 1
    lines += ["## Rule (b) on every dev request (request text only)", "", "| stratum | requests | CLARIFY_MULTI_METRIC |", "|---|---|---|"]
    for stratum in sorted({k[0] for k in firing}):
        lines.append(f"| {stratum} | {firing[(stratum, True)] + firing[(stratum, False)]} | {firing[(stratum, True)]} |")
    lines.append("")
    lines += ["## Every proposal whose validator outcome changed", "", "| run | model | stratum | request | frozen validator | +R |", "|---|---|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d.replace('|', '/')} | {e} | {f} |" for a, b, c, d, e, f in changes]
    (TASK / "analysis").mkdir(exist_ok=True)
    (TASK / "analysis/AM127_4_DEV_EFFECT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:40]))
    print(len(changes), "changes")


if __name__ == "__main__":
    main()
