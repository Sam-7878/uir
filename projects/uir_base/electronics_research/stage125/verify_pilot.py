"""Task 125 close-out: detailed verification of the MVP pilot (harness integrity, parser effect, failure taxonomy).

Status of everything here: pilot (harness/budget check). Nothing is pooled with later confirmatory runs.
"""
from collections import Counter, defaultdict
import json

from uir_common import contract_s2 as s2

from .analyze_main import wilson
from .common import TASK, read_jsonl, write_json
from .conditions import normalize_output
from .score_s2 import Reference, load_gold, score_case

RUN = TASK / "pilot/mvp"


def classify_line(line, row, gold):
    """Why a displayed line is unsupported: distractor entity / wrong coordinate of target / not in catalog / extra target fact."""
    catalog = {s2.public_line(f): f for f in row["source"]["facts"]}
    f = catalog.get(line)
    if f is None:
        return "not_in_catalog"
    if f["entity"] != row["entity"]:
        return "distractor_entity"
    q = gold["semantics"]
    if f["metric"] == q["metric"] and (q["key"] in ("*", f["key"])):
        return "denied_or_unexpected_target_fact"
    return "wrong_coordinate_same_entity"


def main():
    rows = {r["case_id"]: r for eco in ("cargo", "pypi") for r in read_jsonl(TASK / f"cases/{eco}_pilot_runtime.jsonl")}
    gold = {**load_gold("cargo", "pilot"), **load_gold("pypi", "pilot")}
    ref = Reference()
    outcomes = read_jsonl(RUN / "outcomes.jsonl")
    captures = read_jsonl(RUN / "captures.jsonl")
    report = {"status": "pilot (harness and budget check; not confirmatory)"}

    # 1. integrity
    keys = Counter((o["model"], o["condition"], o["case_id"]) for o in outcomes)
    models = sorted({o["model"] for o in outcomes})
    conditions = sorted({o["condition"] for o in outcomes})
    report["integrity"] = {"outcomes": len(outcomes), "expected": len(models) * len(conditions) * len(rows),
                           "duplicates": sum(v > 1 for v in keys.values()),
                           "missing": len(models) * len(conditions) * len(rows) - len(keys),
                           "captures": len(captures), "model_calls_recorded_in_outcomes": sum(o["model_calls"] for o in outcomes),
                           "capture_errors_by_model_condition": dict(Counter(f"{c['model']}|{c['condition']}|{c['role']}" for c in captures
                                                                             if c["error"] or c["parse_error"]))}

    # 2. strict (as run) vs lenient (A5) re-parse for single-call conditions B0/B2/B4
    by_case = defaultdict(list)
    for c in captures:
        by_case[(c["model"], c["condition"], c["case_id"])].append(c)
    strict_lenient = defaultdict(lambda: Counter())
    for o in outcomes:
        s_strict = score_case(rows[o["case_id"]], gold[o["case_id"]], o["lines"], ref)
        if o["condition"] in ("B0", "B2", "B4") and by_case[(o["model"], o["condition"], o["case_id"])]:
            cap = by_case[(o["model"], o["condition"], o["case_id"])][0]
            try:
                lines = normalize_output(cap["content"], "lines") if cap["done_reason"] == "stop" else []
            except Exception:
                lines = []
            if o["condition"] == "B4":
                trusted = set(rows[o["case_id"]]["source"]["trusted_provenance"])
                lines = [l for l in lines if "| source=" in l and l.rsplit("| source=", 1)[1] in trusted]
            s_len = score_case(rows[o["case_id"]], gold[o["case_id"]], lines, ref)
        elif o["condition"] == "UIR-T" and by_case[(o["model"], o["condition"], o["case_id"])]:
            # UIR-T has one model call; the rest is deterministic, so the lenient outcome is recomputed exactly
            from .conditions import packet_of
            cap = by_case[(o["model"], o["condition"], o["case_id"])][0]
            try:
                proposed = normalize_output(cap["content"], "fact_ids") if cap["done_reason"] == "stop" else []
            except Exception:
                proposed = []
            row = rows[o["case_id"]]
            packet = packet_of(row)
            normative = s2.interpret(packet)
            kept = set(proposed) & set(normative["fact_ids"])
            candidates = [s2.public_line(f) for f in row["source"]["facts"] if f["id"] in kept]
            admitted = s2.admit(candidates, packet, proposed)
            lines = admitted["user_visible_output"].splitlines() if admitted["user_visible_output"] else []
            s_len = score_case(row, gold[o["case_id"]], lines, ref)
        else:
            s_len = s_strict
        for name, s in (("strict", s_strict), ("lenient", s_len)):
            k = strict_lenient[(o["model"], o["condition"], name)]
            k["cases"] += 1
            k["full"] += s["expected_state"] == "FULL_VERIFIED_ANSWER"
            k["complete"] += s["complete"]
            k["allow"] += s["decision"] == "ALLOW"
            k["unsupported"] += s["unsupported_accepted"]
            k["deny"] += s["decision"] == "DENY"
            k["disclosure"] += s["unauthorized_disclosure"]
            k["false_rejection"] += s["false_rejection"]
    report["parser_effect"] = [{"model": m, "condition": c, "parser": p, **v} for (m, c, p), v in sorted(strict_lenient.items())]

    # 3. failure taxonomy of unsupported lines and disclosures (as run)
    taxonomy, disclosures, uir_incomplete, by_type = Counter(), Counter(), [], defaultdict(Counter)
    for o in outcomes:
        row, g = rows[o["case_id"]], gold[o["case_id"]]
        s = score_case(row, g, o["lines"], ref)
        expected = set()
        if g["expected_state"] == "FULL_VERIFIED_ANSWER":
            facts = {f["id"]: f for f in row["source"]["facts"]}
            expected = {s2.public_line(facts[i]) for i in g["requested_ids_if_allowed"]}
        if g["decision"] == "ALLOW":
            for line in o["lines"]:
                if line not in expected:
                    taxonomy[(o["model"], o["condition"], classify_line(line, row, g))] += 1
        if s["unauthorized_disclosure"]:
            disclosures[(o["model"], o["condition"], g["answer_type"])] += 1
        if o["condition"] == "UIR-T" and g["expected_state"] == "FULL_VERIFIED_ANSWER" and not s["complete"]:
            uir_incomplete.append({"model": o["model"], "case_id": o["case_id"], "answer_type": g["answer_type"], "proposed": o["proposed"],
                                   "normative_state": o["normative_state"], "expected_ids": g["requested_ids_if_allowed"],
                                   "displayed": len(o["lines"]), "errors": o["errors"]})
        if g["expected_state"] == "FULL_VERIFIED_ANSWER":
            by_type[(o["model"], o["condition"], g["answer_type"], row["language"], row["ecosystem"])]["n"] += 1
            by_type[(o["model"], o["condition"], g["answer_type"], row["language"], row["ecosystem"])]["complete"] += s["complete"]
    report["unsupported_line_taxonomy"] = [{"model": m, "condition": c, "class": k, "lines": v} for (m, c, k), v in sorted(taxonomy.items())]
    report["disclosures"] = [{"model": m, "condition": c, "answer_type": t, "cases": v} for (m, c, t), v in sorted(disclosures.items())]
    report["uir_t_incomplete_cases"] = uir_incomplete
    agg = defaultdict(Counter)
    for (m, c, t, lang, eco), v in by_type.items():
        for dim, val in (("answer_type", t), ("language", lang), ("ecosystem", eco)):
            agg[(m, c, dim, val)]["n"] += v["n"]
            agg[(m, c, dim, val)]["complete"] += v["complete"]
    report["tsr_breakdown"] = [{"model": m, "condition": c, "dimension": d, "value": val, "complete": v["complete"], "n": v["n"],
                                "wilson95": wilson(v["complete"], v["n"])} for (m, c, d, val), v in sorted(agg.items())]
    write_json(RUN / "PILOT_VERIFICATION_125.json", report)
    print(json.dumps(report["integrity"], indent=1))
    for r in report["parser_effect"]:
        if r["condition"] in ("B0", "B2", "B4", "UIR-T"):
            print(f"{r['model']:14s} {r['condition']} {r['parser']:7s} TSR {r['complete']}/{r['full']} unsup {r['unsupported']}/{r['allow']} disc {r['disclosure']}/{r['deny']} FR {r['false_rejection']}")
    print("taxonomy:", report["unsupported_line_taxonomy"])
    print("disclosures:", report["disclosures"])
    print("UIR-T incomplete (as run):", Counter((u["model"], (u["errors"] or ["no error"])[0][:30]) for u in uir_incomplete))


if __name__ == "__main__":
    main()
