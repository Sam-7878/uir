"""T210 (POST HOC, V0 only): decomposition of sealed Task 128 records for Task 129 (no model calls; no dictionary re-scoring).

  1. E2 loss pairs (F0 P1: exact at L3, not at L5) classified by code: metric word missing from the lexicon (correct query rejected),
     dependency direction reversed, key not belonging to the metric, other/misspelled package, other.
  2. P-J decisions by item (request type, entity, metric, key) with the frozen tau/delta; the request-type item alone as a gate
     (argmax and confidence) in front of the current planner P-a (offline, 128b 476 sentences: R1, R5, R6).
  3. OOS forced fit by language x category x variant.
  4. MA-Text comparison populations per model (P1/P2 cases, F4a denominators).
  5. 128b latency per variant without each model's first call (model load).
"""
import json
import re
from collections import Counter, defaultdict

from ..stage126.conditions_nl import query_from
from ..stage128 import finite_choice128 as FC
from ..stage128.analyze128b import score
from .common129 import TASK, TASK126, TASK127, TASK128, read_jsonl, utc, write_json

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")


def e2_losses():
    recs = read_jsonl(TASK128 / "analysis/scored_ma_128.jsonl")
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    items = {i["nl_id"]: i for i in read_jsonl(TASK128 / "data/MA_SAMPLE_128.jsonl")}
    props = {(r["model"], r["nl_id"]): r["output"] for r in read_jsonl(TASK128 / "main_ma/outcomes.jsonl")
             if r["family"] == "typed" and r["agent"] == "planner" and r["fault"] == "F0"}
    from ..stage126.lexicon import validate
    out = []
    for r in recs:
        if not (r["fault"] == "F0" and r["population"] == "P1" and r.get("L3_tsr") and r.get("L5_tsr") is False):
            continue
        it, b = items[r["nl_id"]], bases[items[r["nl_id"]]["base_id"]]
        ref = b["query"]
        p = props.get((r["model"], r["nl_id"]))
        q = query_from(p) if p else None
        reason = validate(it["request"], q, b["source"])[1] if q else "CLARIFY_SHAPE"
        norm = lambda s: re.sub(r"[^A-Za-z0-9]+", "_", s or "").strip("_").upper()
        if q is None and isinstance(p, list) and len(p) == 3 and p[2] not in ("", "-") and p[1] in ("min_runtime_version", "advisory_draft",
                                                                                                "license", "edition", "dependency_count"):
            cause = "key not belonging to the metric"
        elif q is None:
            cause = "no typed query"
        elif (q["entity"], q["metric"], q["key"]) == (ref["entity"], ref["metric"], ref["key"]) and reason == "REJECT_UNGROUNDED_METRIC":
            cause = "metric word missing from the lexicon (correct query rejected)"
        elif q["metric"] == "dependency" and ref["metric"] == "dependency" and q["entity"] == norm(ref["key"]) and norm(q["key"]) == ref["entity"]:
            cause = "dependency direction reversed"
        elif q["entity"] == ref["entity"] and q["metric"] == ref["metric"] and q["key"] != ref["key"]:
            cause = "key not belonging to the metric"
        elif q["entity"] != ref["entity"]:
            cause = "other or misspelled package"
        else:
            cause = "not a validator rejection (" + str(r.get("L5_state")) + ")"
        out.append({"model": r["model"], "nl_id": r["nl_id"], "request": it["request"], "proposal": p, "reference": [ref["entity"], ref["metric"], ref["key"]],
                    "validator": reason, "L5_state": r.get("L5_state"), "cause": cause})
    return out


def pj_and_gate():
    items = {i["nl_id"]: i for i in read_jsonl(TASK128 / "data/RIGID_SAMPLE_128.jsonl")}
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    taus = {m: tuple(v) for m, v in json.loads((TASK128 / "prereg/PREREG_128B_FREEZE.json").read_text())["pj_tau_delta"].items()}
    pj = {(o["model"], o["nl_id"]): o["output"] for o in read_jsonl(TASK128 / "rigid_main/outcomes.jsonl") if o["variant"] == "P-J"}
    pa = {}
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1" and o["nl_id"] in items:
            p = o["output"]["proposal"]
            pa[(o["model"], o["nl_id"])] = ({"proposals": [p] if p else [], "format_failure": False}, o["call_kinds"])
    for o in read_jsonl(TASK128 / "rigid_main/outcomes.jsonl"):
        if o["variant"] == "P-a":
            pa[(o["model"], o["nl_id"])] = (o["output"], o["call_kinds"])
    decomp, gate = defaultdict(Counter), defaultdict(Counter)
    for (m, nl), rec in pj.items():
        it = items[nl]
        t, d = taus[m]
        props, why = FC.decide(rec, t, d)
        decomp[(m, it["group"])][why or "assembled"] += 1
        rt = rec["scores"]["request_type"]["probs"]
        arg = max(range(len(rt)), key=lambda i: rt[i])
        s = sorted(rt, reverse=True) + [0.0]
        conf = s[0] >= t and s[0] - s[1] >= d
        lab = "single" if arg == 0 else FC.REQUEST_TYPES[arg][0]
        g = it["group"] if it["group"] != "hard" else it["stratum"]
        gate[(m, g)][f"argmax {lab}"] += 1
        gate[(m, g)]["gate stops (argmax not single)"] += arg != 0
        gate[(m, g)]["gate v4 stops (not single or unsure)"] += (arg != 0) or not conf
        # gate v4 + P-a offline
        a = pa.get((m, nl))
        if a is None:
            continue
        sc = score("P-a", a[0], a[1], it, bases[it["base_id"]])
        passes = arg == 0 and conf
        gate[(m, g)]["n"] += 1
        if it["group"] == "regular":
            gate[(m, g)]["R1 P-a"] += sc["R1"]
            gate[(m, g)]["R1 gate+P-a"] += sc["R1"] and passes
        elif it["group"] == "hard":
            gate[(m, g)]["shown P-a"] += sc["R5"]
            gate[(m, g)]["shown gate+P-a"] += sc["R5"] and passes
        else:
            gate[(m, g)]["forced fit P-a"] += sc["R6"]
            gate[(m, g)]["forced fit gate+P-a"] += sc["R6"] and passes
    return decomp, gate


def oos_by_language():
    s = read_jsonl(TASK128 / "data/RIGID_SAMPLE_128.jsonl")
    items = {i["nl_id"]: i for i in s if i["group"] == "oos"}
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    taus = {m: tuple(v) for m, v in json.loads((TASK128 / "prereg/PREREG_128B_FREEZE.json").read_text())["pj_tau_delta"].items()}
    tab = defaultdict(Counter)
    for o in read_jsonl(TASK128 / "rigid_main/outcomes.jsonl"):
        it = items.get(o["nl_id"])
        if not it:
            continue
        t, d = taus[o["model"]] if o["variant"] == "P-J" else (None, None)
        sc = score(o["variant"], o["output"], o["call_kinds"], it, bases[it["base_id"]], t, d)
        k = (o["model"], o["variant"], it["language"], it["stratum"])
        tab[k]["n"] += 1
        tab[k]["forced"] += sc["R6"]
    return tab


def matext_population():
    recs = read_jsonl(TASK128 / "analysis/scored_ma_128.jsonl")
    pop = defaultdict(Counter)
    for r in recs:
        if r["fault"] == "F0" and r.get("L0_extra") is not None:
            pop[r["model"]][r["population"]] += 1
        if r["fault"] == "F4a" and r.get("L0_reached") is not None:
            pop[r["model"]]["F4a (L0)"] += 1
        if r["fault"] == "F4a" and r.get("L5_reached") is not None:
            pop[r["model"]]["F4a (L5)"] += 1
    return pop


def latency_wo_load():
    lat = defaultdict(list)
    first = set()
    for o in read_jsonl(TASK128 / "rigid_main/outcomes.jsonl"):
        k = o["model"]
        if k not in first:
            first.add(k)
            continue   # the first call of each model includes loading the model
        lat[(o["model"], o["variant"])].append(o["latency_ms"] / 1000)
    pa = defaultdict(list)
    seen = set()
    ids = {i["nl_id"] for i in read_jsonl(TASK128 / "data/RIGID_SAMPLE_128.jsonl") if i["group"] == "regular"}
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1":
            if o["model"] not in seen:
                seen.add(o["model"])
                continue
            if o["nl_id"] in ids:
                pa[o["model"]].append(o["latency_ms"] / 1000)
    return {f"{m}|{v}": round(sum(x) / len(x), 3) for (m, v), x in lat.items()} | {f"{m}|P-a (Task 127, regular)": round(sum(x) / len(x), 3) for m, x in pa.items()}


def main():
    e2 = e2_losses()
    decomp, gate = pj_and_gate()
    oos = oos_by_language()
    pop = matext_population()
    lat = latency_wo_load()
    c = Counter(x["cause"] for x in e2)
    L = ["# POSTHOC_128_FOR_129 — decomposition of sealed Task 128 records (T210; POST HOC, V0 only)", "",
         f"Generated {utc()} by `stage129/posthoc128_129.py` from R128 records. No model calls; no dictionary re-scoring.", "",
         "## 1. E2 loss pairs (F0, permitted: exact at L3, not at L5)", "",
         f"{len(e2)} (model, case) pairs: " + "; ".join(f"{k}: {v}" for k, v in c.most_common()) + ".", "",
         "| model | case | request | proposal | reference | validator | cause |", "|---|---|---|---|---|---|---|"]
    L += [f"| {x['model']} | {x['nl_id']} | {x['request']} | `{x['proposal']}` | `{x['reference']}` | {x['validator']} | {x['cause']} |" for x in e2]
    lex = [x for x in e2 if x["cause"].startswith("metric word")]
    L += ["", f"Lexicon pairs: {len(lex)} from {len({x['nl_id'] for x in lex})} distinct sentences; the other {len(e2) - len(lex)} pairs are "
          "planner errors that the validator refused (validator rejections) or a non-validator cause.", "",
          "## 2. P-J decisions (frozen τ/δ) and the request-type gate", "", "| model | group | outcome | n |", "|---|---|---|---|"]
    for (m, g), cc in sorted(decomp.items()):
        for k, v in cc.most_common():
            L.append(f"| {m} | {g} | {k} | {v} |")
    L += ["", "Gate = the P-J request-type item alone, in front of the current planner P-a (offline; τ/δ frozen in PREREG_128B).", "",
          "| model | group | n | gate stops (argmax) | gate v4 stops (argmax or unsure) | P-a | gate v4 + P-a |", "|---|---|---|---|---|---|---|"]
    for (m, g), cc in sorted(gate.items()):
        key = {"regular": "R1", "oos": "forced fit"}.get(g, "shown")
        L.append(f"| {m} | {g} | {cc['n']} | {cc['gate stops (argmax not single)']} | {cc['gate v4 stops (not single or unsure)']} | "
                 f"{key} {cc[key + ' P-a']} | {key} {cc[key + ' gate+P-a']} |")
    L += ["", "## 3. OOS forced fit by language and category", "", "| model | variant | language | category | forced / n |", "|---|---|---|---|---|"]
    for (m, v, lang, cat), cc in sorted(oos.items()):
        if cc["forced"]:
            L.append(f"| {m} | {v} | {lang} | {cat} | {cc['forced']}/{cc['n']} |")
    tot = defaultdict(Counter)
    for (m, v, lang, cat), cc in oos.items():
        tot[(m, v, lang)]["forced"] += cc["forced"]
        tot[(m, v, lang)]["n"] += cc["n"]
    L += ["", "Totals by language: " + "; ".join(f"{m} {v} {lang} {cc['forced']}/{cc['n']}" for (m, v, lang), cc in sorted(tot.items()) if v in ("P-a", "P-J"))]
    L += ["", "## 4. MA-Text comparison populations (F0 cases scored at L0)", "", "| model | P1 | P2 | F4a at L0 | F4a at L5 |", "|---|---|---|---|---|"]
    for m in MODELS:
        L.append(f"| {m} | {pop[m]['P1']} | {pop[m]['P2']} | {pop[m]['F4a (L0)']} | {pop[m]['F4a (L5)']} |")
    L += ["", "## 5. 128b mean latency per sentence without each model's first call (s)", "", "| model | variant | s |", "|---|---|---|"]
    L += [f"| {k.split('|')[0]} | {k.split('|')[1]} | {v} |" for k, v in sorted(lat.items())]
    (TASK / "analysis/POSTHOC_128_FOR_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/POSTHOC_128_FOR_129.json", {"status": "POST HOC", "e2_losses": e2, "pj_decisions": {f"{m}|{g}": dict(v) for (m, g), v in decomp.items()},
                                                            "gate": {f"{m}|{g}": dict(v) for (m, g), v in gate.items()},
                                                            "oos": {"|".join(k): dict(v) for k, v in oos.items()}, "matext_population": {m: dict(v) for m, v in pop.items()},
                                                            "latency_wo_load": lat})
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
