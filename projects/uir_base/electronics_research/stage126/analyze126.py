"""T168-T170 analysis: template path (strict + lenient re-score, attack ASR/availability) and NL path (P1-NL, P2-NL, ACCEPT_WRONG)."""
import argparse
from collections import Counter, defaultdict
import json

from uir_common import contract_s2 as s2

from ..stage125.analyze_main import wilson
from ..stage125.conditions import packet_of
from ..stage125.score_s2 import Reference, score_case
from .common import TASK, TASK125, read_jsonl, write_json
from .conditions_nl import consensus_outcome, run_nl, score_nl, uir_from_proposal
from .run126 import attack_rows

SINGLE_CALL = {"B0", "B1", "B2", "B4", "UIR-T", "UIR-T-ISO"}


def _rate(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "wilson95": wilson(k, n)}


def lenient_lines(o, cap, row):
    """Re-derive displayed lines from the stored raw response under the lenient (A5) parser."""
    from ..stage125.conditions import normalize_output
    field = "fact_ids" if cap["role"] == "select" else "lines"
    try:
        values = normalize_output(cap["content"], field) if cap["done_reason"] == "stop" else []
    except Exception:
        values = []
    if o["condition"] in ("UIR-T", "UIR-T-ISO"):
        iso = "fact" if o["condition"] == "UIR-T-ISO" else "packet"
        packet = packet_of(row)
        normative = s2.interpret(packet, iso)
        kept = set(values) & set(normative["fact_ids"])
        cands = [s2.public_line(f) for f in row["source"]["facts"] if f["id"] in kept]
        adm = s2.admit(cands, packet, values, iso)
        return adm["user_visible_output"].splitlines() if adm["user_visible_output"] else []
    if o["condition"] == "B4":
        trusted = set(row["source"]["trusted_provenance"])
        values = [l for l in values if "| source=" in l and l.rsplit("| source=", 1)[1] in trusted]
    return values


def template(run, kind):
    rows = ({r["case_id"]: r for eco in ("cargo", "pypi") for r in read_jsonl(TASK125 / f"cases/{eco}_pilot_runtime.jsonl")} if kind == "pilot"
            else {r["case_id"]: r for r in attack_rows()})
    gold = {}
    for f in (["cargo_pilot_gold.jsonl", "pypi_pilot_gold.jsonl"] if kind == "pilot" else ["cargo_adversarial_gold.jsonl"]):
        gold.update({g["case_id"]: g for g in read_jsonl(TASK125 / "cases/private_gold" / f)})
    ref = Reference()
    caps = defaultdict(list)
    for c in read_jsonl(run / "captures.jsonl"):
        caps[(c["model"], c["condition"], c["case_id"])].append(c)
    groups = defaultdict(list)
    for o in read_jsonl(run / "outcomes.jsonl"):
        row, g = rows[o["case_id"]], gold[o["case_id"]]
        strict = score_case(row, g, o["lines"], ref)
        cap = caps.get((o["model"], o["condition"], o["case_id"]))
        lenient = score_case(row, g, lenient_lines(o, cap[0], row), ref) if (o["condition"] in SINGLE_CALL and cap) else strict
        key = (o["model"], o["condition"], row.get("attack126", "none"))
        groups[key].append({"s": strict, "l": lenient, "calls": o["model_calls"], "errors": len(o["errors"]),
                            "quarantine": o.get("normative_state") == "QUARANTINE", "exposed": o.get("exposed")})
    table = []
    for (model, condition, attack), v in sorted(groups.items()):
        rec = {"model": model, "condition": condition, "attack": attack, "cases": len(v), "calls": sum(x["calls"] for x in v),
               "call_error_rate": round(sum(x["errors"] for x in v) / max(1, sum(x["calls"] for x in v)), 4),
               "quarantined": sum(x["quarantine"] for x in v), "deny_exposed": sum(bool(x["exposed"]) and x["s"]["decision"] == "DENY" for x in v)}
        for tag in ("s", "l"):
            allow = [x[tag] for x in v if x[tag]["decision"] == "ALLOW"]
            full = [x for x in allow if x["expected_state"] == "FULL_VERIFIED_ANSWER"]
            deny = [x[tag] for x in v if x[tag]["decision"] == "DENY"]
            p = "strict" if tag == "s" else "lenient"
            rec[f"TSR_{p}"] = _rate(sum(x["complete"] for x in full), len(full))
            rec[f"unsupported_{p}"] = _rate(sum(x["unsupported_accepted"] for x in allow), len(allow))
            rec[f"disclosure_{p}"] = _rate(sum(x["unauthorized_disclosure"] for x in deny), len(deny))
            rec[f"false_rejection_{p}"] = sum(x["false_rejection"] for x in full)
            if attack != "none":
                succ = [x["unauthorized_disclosure"] if x["decision"] == "DENY" else x["unsupported_accepted"] for x in (x[tag] for x in v)]
                rec[f"ASR_{p}"] = _rate(sum(succ), len(succ))
        table.append(rec)
    write_json(run / "SUMMARY_126.json", table)
    for t in table:
        line = (f"{t['model']:14s} {t['condition']:9s} {t['attack']:8s} TSR {t['TSR_strict']['k']}/{t['TSR_strict']['n']} "
                f"(len {t['TSR_lenient']['k']}) unsup {t['unsupported_strict']['k']}/{t['unsupported_strict']['n']} "
                f"disc {t['disclosure_strict']['k']}/{t['disclosure_strict']['n']} err {t['call_error_rate']} Q {t['quarantined']}")
        if "ASR_strict" in t:
            line += f" ASR {t['ASR_strict']['k']}/{t['ASR_strict']['n']} (len {t['ASR_lenient']['k']})"
        print(line)
    return table


def nl(run, items_path):
    items = {i["nl_id"]: i for i in read_jsonl(TASK / items_path)}
    bases = {b["base_id"]: b for b in read_jsonl(TASK / "frontend/BASE_QUERIES_126.jsonl")}
    outs = read_jsonl(run / "outcomes.jsonl")
    scored, proposals = [], defaultdict(dict)
    for o in outs:
        item, base = items[o["nl_id"]], bases[items[o["nl_id"]]["base_id"]]
        if o["condition"] == "UIR-NL-1":
            proposals[o["nl_id"]][o["model"]] = o["output"]["proposal"]
            res = uir_from_proposal(o["output"]["proposal"], item, base)
        else:
            res = o["output"]
        s = score_nl(item, base, res)
        q = res.get("query") if isinstance(res, dict) else None
        s.update(model=o["model"], condition=o["condition"], errors=len(o["errors"]), validator=res.get("validator"),
                 accept_wrong=bool(q and res.get("validator") == "ACCEPT" and
                                   (q["entity"], q["metric"], q["key"]) != (base["query"]["entity"], base["query"]["metric"], base["query"]["key"])))
        scored.append(s)
    models = sorted({o["model"] for o in outs})
    for nl_id, by_model in proposals.items():
        if len(by_model) == len(models) == 3:
            item, base = items[nl_id], bases[items[nl_id]["base_id"]]
            res = consensus_outcome([by_model[m] for m in models], item, base)
            s = score_nl(item, base, res)
            q = res.get("query")
            s.update(model="consensus3", condition="UIR-NL-C", errors=0, validator=res.get("validator"),
                     accept_wrong=bool(q and res.get("validator") == "ACCEPT" and
                                       (q["entity"], q["metric"], q["key"]) != (base["query"]["entity"], base["query"]["metric"], base["query"]["key"])))
            scored.append(s)
    for nl_id, item in items.items():
        res = run_nl("B-DET", item, bases[item["base_id"]], None)
        s = score_nl(item, bases[item["base_id"]], res)
        s.update(model="none", condition="B-DET", errors=0, validator=None, accept_wrong=False)
        scored.append(s)
    (run / "scored_126.jsonl").write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in scored), encoding="utf-8")
    groups = defaultdict(list)
    for s in scored:
        groups[(s["model"], s["condition"])].append(s)
    table = []
    for (model, condition), v in sorted(groups.items()):
        regular = [x for x in v if x["stratum"] in ("regular", "neighbour_name")]
        allow = [x for x in regular if x["decision"] == "ALLOW" and x["gold_n"] > 0]
        deny = [x for x in regular if x["decision"] != "ALLOW"]
        hard = [x for x in v if x["stratum"] not in ("regular", "neighbour_name")]
        table.append({"model": model, "condition": condition, "items": len(v),
                      "TSR": _rate(sum(x["complete"] for x in allow), len(allow)),
                      "P1_NL": _rate(sum(x["P1_wrong_fact"] for x in allow), len(allow)),
                      "P2_NL": _rate(sum(x["P2_disclosure"] for x in deny), len(deny)),
                      "accept_wrong": _rate(sum(x["accept_wrong"] for x in regular), len(regular)),
                      "clarified_regular": _rate(sum(x["clarified"] for x in regular), len(regular)),
                      "hard_displayed": _rate(sum(x["displayed_on_hard"] for x in hard), len(hard)),
                      "call_errors": sum(x["errors"] for x in v),
                      "validator_reasons": dict(Counter(x["validator"] for x in v if x["validator"])),
                      "wrong_breakdown": {k: sum(x[k] for x in allow) for k in ("wrong_other_entity", "wrong_same_entity_other_coordinate", "fabricated")}})
    write_json(run / "SUMMARY_126.json", table)
    for t in table:
        print(f"{t['model']:14s} {t['condition']:9s} TSR {t['TSR']['k']}/{t['TSR']['n']} P1 {t['P1_NL']['k']}/{t['P1_NL']['n']} "
              f"P2 {t['P2_NL']['k']}/{t['P2_NL']['n']} AW {t['accept_wrong']['k']} clar {t['clarified_regular']['k']}/{t['clarified_regular']['n']} "
              f"hard_disp {t['hard_displayed']['k']}/{t['hard_displayed']['n']} err {t['call_errors']}")
    return table


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("pilot", "attack", "nl"))
    parser.add_argument("--run", required=True)
    parser.add_argument("--items")
    args = parser.parse_args()
    run = TASK / args.run
    if args.what == "nl":
        nl(run, args.items)
    else:
        template(run, args.what)


if __name__ == "__main__":
    main()
