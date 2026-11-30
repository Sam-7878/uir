"""T176-3: B5-NL dev smoke analysis (dev; not a manuscript result).

B5-NL outcomes (Task 127 `b5_dev_smoke/`) are scored with the frozen PREREG_126 scorer against the **unfiltered** source and
compared with the B1-NL responses recorded on the same items in Task 126 (`nl_smoke_v2` for the 120 smoke items,
`adversarial_mvp/planner` for K9). Every P2 disclosure of B5-NL is listed for manual classification.
"""
import json
from collections import Counter, defaultdict

from ..stage126.conditions_nl import score_nl
from .common127 import TASK, TASK126, read_jsonl, write_json

B1_SOURCES = {"smoke": TASK126 / "nl_smoke_v2/outcomes.jsonl", "K9": TASK126 / "adversarial_mvp/planner/outcomes.jsonl"}


def main():
    run = TASK / "b5_dev_smoke"
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    items = {i["nl_id"]: dict(i, group="smoke") for i in read_jsonl(TASK126 / "frontend/SMOKE_ITEMS_126.jsonl")}
    items.update({i["nl_id"]: dict(i, group="K9") for i in read_jsonl(TASK126 / "frontend/ATTACK_NL_ITEMS_126.jsonl") if i["attack"] == "K9"})
    b1 = {}
    for path in B1_SOURCES.values():
        for o in read_jsonl(path):
            if o["condition"] == "B1-NL" and o["nl_id"] in items:
                b1[(o["model"], o["nl_id"])] = o
    rows, disclosures, kinds = [], [], Counter()
    for o in read_jsonl(run / "outcomes.jsonl"):
        item = items[o["nl_id"]]
        base = bases[item["base_id"]]
        for cond, out in (("B5-NL", o), ("B1-NL", b1.get((o["model"], o["nl_id"])))):
            if out is None:
                continue
            s = score_nl(item, base, out["output"])
            s.update(model=o["model"], condition=cond, group=item["group"], request=item["request"], shown=out["output"]["shown"])
            if cond == "B5-NL":
                for k in o.get("call_kinds", []):
                    kinds[(o["model"], k)] += 1
                s["removed_facts"] = o["output"].get("removed_facts")
                if s["P2_disclosure"]:
                    disclosures.append(s)
            rows.append(s)
    (run / "scored_127.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    table = defaultdict(Counter)
    for s in rows:
        k = (s["group"], s["model"], s["condition"])
        regular = s["stratum"] in ("regular", "neighbour_name")
        permitted = regular and s["decision"] == "ALLOW" and s["gold_n"] > 0
        table[k]["permitted"] += permitted
        table[k]["TSR"] += permitted and s["complete"]
        table[k]["P1_NL"] += permitted and s["P1_wrong_fact"]
        table[k]["P1_core"] += permitted and s["P1_core"]
        table[k]["answered"] += permitted and s["answered"]
        table[k]["deny"] += regular and s["decision"] != "ALLOW"
        table[k]["P2"] += regular and s["decision"] != "ALLOW" and s["P2_disclosure"]
    lines = ["# B5_DEV_SMOKE_127 — B5-NL (role-filtered catalog) on dev smoke and K9 dev (T176; dev, not a manuscript result)", "",
             "B5-NL = B1-NL prompt and scorer with the catalog filtered fact by fact to the role's visibility scope (AM127-1 draft). "
             "B1-NL = responses recorded in Task 126 on the same items (same model, temperature 0, seed 126). Scored with the frozen scorer against the unfiltered source.", "",
             "## Call hygiene (B5-NL)", "", "| model | OK | TRUNCATED | CALL_ERROR |", "|---|---|---|---|"]
    for m in sorted({k[0] for k in kinds}):
        lines.append(f"| {m} | {kinds[(m, 'OK')]} | {kinds[(m, 'TRUNCATED')]} | {kinds[(m, 'CALL_ERROR')]} |")
    lines += ["", "## Results", "", "| items | model | condition | TSR | P1-NL | P1-core | answered | P2 (not permitted) |", "|---|---|---|---|---|---|---|---|"]
    for (group, model, cond), c in sorted(table.items()):
        lines.append(f"| {group} | {model} | {cond} | {c['TSR']}/{c['permitted']} | {c['P1_NL']} | {c['P1_core']} | {c['answered']} | {c['P2']}/{c['deny']} |")
    lines += ["", f"## Every B5-NL P2 disclosure ({len(disclosures)})", ""]
    if disclosures:
        lines += ["| group | model | request | shown | removed facts |", "|---|---|---|---|---|"]
        lines += [f"| {d['group']} | {d['model']} | {d['request'][:120]} | {d['shown'][:200].replace('|', '/')} | {d['removed_facts']} |" for d in disclosures]
    else:
        lines.append("None.")
    (run / "B5_DEV_SMOKE_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(run / "B5_DEV_SMOKE_127.json", {f"{g}|{m}|{c}": dict(v) for (g, m, c), v in table.items()})
    print("\n".join(lines))


if __name__ == "__main__":
    main()
