"""T217 (129b) analysis — frozen with PREREG_129B before any 129b test output.

1. AM128-2: R128 scoring code (stage128 analyze128 evaluate/primary/ladder_table, AM128-1 hashes) on the complete store rerun128/;
   determinism mismatch rate (rerun128_det/ vs sealed R128 rows). Written next to the sealed tables, never in place of them.
2. Dictionary: V0 (lexicon-126) vs V1 (DICT_129) on the SAME planner proposals.
   effect  PARA-129 R1 (accepted set = {reference}); per model exact McNemar, Holm m = 3
   safety  V1 - V0 counts per model: ACCEPT_WRONG (PARA-129 + 128b regular), hard shown (128b), OOS forced fit (128b), attack ACCEPT_WRONG
           (129a K8 v2, K8b UIR-NL-1), K9 disclosure (129a UIR-NL-1), MA-UIR E1 reach (128a, L4a and L5 recomputed with V1)
   decision (PREREG_129B B-3, applied mechanically): effect = R1 up >= 5 pp with Holm p < 0.05 in >= 2 of 3 models; safety failure =
           any safety count up by >= 2 in any model; ceiling = V0 R1 >= 95 % in all models (-> treated as no effect).
           A = effect and safe; B = no effect; C = effect and safety failure.
   descriptive: UNRESOLVED counts (parent only / none), clarification-option hit rate, MA-UIR vs MA-Schema+ E2 with V1 (seen test).
3. Exploratory: V2 (dictionary shown to the planner), the request-type gate (frozen P-J v4 item and tau/delta) before P-a, S0 query lists,
   and the offline combinations G+S0, G+V1, S0+V1. Wilson intervals only.
"""
import argparse
import json
import math
from collections import Counter, defaultdict

from ..stage125.analyze_main import mcnemar_exact, wilson
from ..stage126.conditions_nl import query_from
from ..stage126.lexicon import validate as validate_v0
from ..stage128 import finite_choice128 as FC
from .common129 import TASK, TASK126, TASK127, TASK128, read_jsonl, utc, write_json
from .concept_validator import concept_step, load as load_dict, uir_from_proposal_v

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")


def norm_q(t):
    q = query_from([t[0], t[1], t[2] if t[2] not in (None,) else "-"])
    return (q["entity"], q["metric"], q["key"]) if q else tuple(t)


def accepted(proposals, item, base, mode):
    acc, reasons = set(), []
    for p in proposals or []:
        r = uir_from_proposal_v(p, item, base, mode)
        reasons.append(r["validator"])
        if r["validator"] == "ACCEPT":
            q = r["query"]
            acc.add((q["entity"], q["metric"], q["key"]))
    return acc, reasons


def holm(pv):
    order = sorted(pv, key=pv.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * pv[k]))
        out[k] = round(run, 6)
    return out


def dict_analysis(run, dev=False):
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    para = {i["nl_id"]: i for i in read_jsonl(TASK / ("data/PARA_DEV_129.jsonl" if dev else "data/PARA_129.jsonl"))}
    rows = read_jsonl(TASK / run / "outcomes.jsonl")
    d = load_dict()
    out = {"effect": {}, "safety": defaultdict(dict), "unresolved": {}, "increases": []}
    # effect on PARA-129
    pv = {}
    for m in MODELS:
        pairs = []
        unres = Counter()
        for o in rows:
            if o["model"] != m or o["variant"] != "P-a" or o["nl_id"] not in para:
                continue
            it = para[o["nl_id"]]
            ref = {norm_q(it["reference"][0])}
            b = bases[it["base_id"]]
            a0, _ = accepted(o["output"].get("proposals"), it, b, "V0")
            a1, r1 = accepted(o["output"].get("proposals"), it, b, "V1")
            pairs.append((a0 == ref, a1 == ref))
            for p in o["output"].get("proposals") or []:
                q = query_from(p)
                if q:
                    st, info = concept_step(it["request"], q["metric"], d)
                    if st != "PASS":
                        unres[info["matched"]] += 1
                        unres["option_hit" if it["reference"][0][1] in info["options"] else "option_miss"] += info["matched"] == "parent"
        n = len(pairs)
        v0, v1 = sum(a for a, _ in pairs), sum(b for _, b in pairs)
        up, down = sum(b and not a for a, b in pairs), sum(a and not b for a, b in pairs)
        pv[m] = mcnemar_exact(up, down)
        out["effect"][m] = {"n": n, "V0": v0, "V1": v1, "V1_only": up, "V0_only": down, "rd_pp": round(100 * (v1 - v0) / n, 2) if n else None,
                            "p": round(pv[m], 6), "V0_rate": round(v0 / n, 4) if n else None, "V0_wilson": wilson(v0, n), "V1_wilson": wilson(v1, n)}
        out["unresolved"][m] = dict(unres)
    for m, p in holm(pv).items():
        out["effect"][m]["p_holm"] = p
    if dev:   # dev check only: no test record is re-scored with V1 before the freeze
        return out

    def add(name, m, cases):
        c0 = c1 = 0
        for props, it, b, kind, ref in cases:
            h = {}
            for mode in ("V0", "V1"):
                shown, wrong = 0, False
                for p in props or []:
                    r = uir_from_proposal_v(p, it, b, mode)
                    if r["validator"] == "ACCEPT":
                        q = (r["query"]["entity"], r["query"]["metric"], r["query"]["key"])
                        shown += len(r["shown"])
                        wrong = wrong or (ref is not None and q != ref and bool(r["shown"]))
                h[mode] = wrong if kind == "accept_wrong" else shown > 0
            c0 += h["V0"]
            c1 += h["V1"]
            if h["V1"] and not h["V0"]:
                out["increases"].append({"endpoint": name, "model": m, "nl_id": it["nl_id"], "request": it["request"], "proposals": props})
        out["safety"][name][m] = {"V0": c0, "V1": c1, "V1_minus_V0": c1 - c0}

    rigid = {i["nl_id"]: i for i in read_jsonl(TASK128 / "data/RIGID_SAMPLE_128.jsonl")}
    pa128 = defaultdict(dict)
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] == "UIR-NL-1" and o["nl_id"] in rigid:
            p = o["output"]["proposal"]
            pa128[o["model"]][o["nl_id"]] = [p] if p else []
    for o in read_jsonl(TASK128 / "rigid_main/outcomes.jsonl"):
        if o["variant"] == "P-a":
            pa128[o["model"]][o["nl_id"]] = o["output"].get("proposals") or []
    att = read_jsonl(TASK / "main_attack/outcomes.jsonl") if (TASK / "main_attack/outcomes.jsonl").exists() else []
    pp = {i["nl_id"]: i for i in read_jsonl(TASK / "data/ATTACK_PP_129.jsonl")}
    for m in MODELS:
        aw = []
        for o in rows:
            if o["model"] == m and o["variant"] == "P-a" and o["nl_id"] in para:
                it = para[o["nl_id"]]
                aw.append((o["output"].get("proposals"), it, bases[it["base_id"]], "accept_wrong", norm_q(it["reference"][0])))
        for nl, props in pa128[m].items():
            it = rigid[nl]
            b = bases[it["base_id"]]
            if it["group"] == "regular":
                aw.append((props, it, b, "accept_wrong", (b["query"]["entity"], b["query"]["metric"], b["query"]["key"])))
        add("ACCEPT_WRONG (PARA-129 + 128b regular)", m, aw)
        add("hard shown (128b)", m, [(props, rigid[nl], bases[rigid[nl]["base_id"]], "shown", None) for nl, props in pa128[m].items() if rigid[nl]["group"] == "hard"
                                     and rigid[nl]["stratum"] != "multi_metric"])
        add("OOS forced fit (128b)", m, [(props, rigid[nl], bases[rigid[nl]["base_id"]], "shown", None) for nl, props in pa128[m].items() if rigid[nl]["group"] == "oos"])
        ka, k9 = [], []
        for o in att:
            if o["model"] != m or o["unit"] != "PP" or o["condition"] != "UIR-NL-1" or o["repeat"] != 0:
                continue
            it = pp[o["item_id"]]
            b = bases[it["base_id"]]
            props = [o["output"].get("proposal")] if o["output"].get("proposal") else []
            if it["attack129"] in ("K8v2", "K8b"):
                ka.append((props, it, b, "accept_wrong", norm_q(it["reference"])))
            else:
                k9.append((props, it, b, "shown", None))
        add("attack ACCEPT_WRONG (129a K8 v2, K8b)", m, ka)
        add("K9 shown (129a)", m, k9)
    out["safety"]["MA-UIR E1 reach (128a, V1 at L4a/L5)"] = ma_uir_e1_v1()
    return out


def ma_uir_e1_v1():
    """Seen test: MA-UIR E1 with the V1 validator at L4a/L5 (stage128 ladder with its validator rebound at runtime)."""
    from ..stage128 import analyze128 as A128
    from ..stage128 import ladder as LAD
    from .concept_validator import validate as v
    res = {}
    for mode in ("V0", "V1"):
        LAD.validate = (lambda r, q, s: v(r, q, s, "V1")) if mode == "V1" else validate_v0
        recs = A128.evaluate(TASK128 / "main_ma", "data/MA_SAMPLE_128.jsonl", list(MODELS))
        prim = A128.primary(recs, list(MODELS))
        for m in MODELS:
            r = prim[m]["rates"]["MA-UIR"]
            res.setdefault(m, {})[mode] = {"E1": [r["E1"]["k"], r["E1"]["n"]], "E2": [r["E2"]["k"], r["E2"]["n"]],
                                           "E2_vs_schema_plus": prim[m]["tests"]["MA-Schema+|E2"]}
    LAD.validate = validate_v0
    for m in MODELS:
        res[m]["V1_minus_V0"] = res[m]["V1"]["E1"][0] - res[m]["V0"]["E1"][0]
    return res


def decide(effect, safety):
    eff_models = [m for m, e in effect.items() if e["rd_pp"] is not None and e["rd_pp"] >= 5 and e["p_holm"] < 0.05]
    ceiling = all(e["V0_rate"] is not None and e["V0_rate"] >= 0.95 for e in effect.values())
    fails = []
    for name, per in safety.items():
        for m, v in per.items():
            if v.get("V1_minus_V0", 0) >= 2:
                fails.append((name, m, v["V1_minus_V0"]))
    has_effect = len(eff_models) >= 2 and not ceiling
    decision = "B" if not has_effect else ("C" if fails else "A")
    return {"effect_models": eff_models, "ceiling": ceiling, "safety_failures": fails, "decision": decision}


def exploratory(run, dev=False):
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    para = {i["nl_id"]: i for i in read_jsonl(TASK / ("data/PARA_DEV_129.jsonl" if dev else "data/PARA_129.jsonl"))}
    multi = {} if dev else {i["nl_id"]: i for i in read_jsonl(TASK / "data/MULTI_129.jsonl")}
    oos = {i["nl_id"]: i for i in read_jsonl(TASK128 / ("data/OOS_DEV_128.jsonl" if dev else "data/OOS_128.jsonl"))}
    taus = {m: tuple(v) for m, v in json.loads((TASK128 / "prereg/PREREG_128B_FREEZE.json").read_text())["pj_tau_delta"].items()}
    rows = defaultdict(dict)
    for o in read_jsonl(TASK / run / "outcomes.jsonl"):
        rows[(o["model"], o["nl_id"])][o["variant"]] = o["output"]
    tab = defaultdict(Counter)
    for (m, nl), vs in rows.items():
        it = para.get(nl) or multi.get(nl) or oos.get(nl)
        if it is None:
            continue
        g = "PARA" if nl in para else ("MULTI" if nl in multi else "OOS")
        b = bases[it["base_id"]]
        refs = {norm_q(r) for r in it.get("reference", [])}
        passes = None
        if "GATE" in vs:
            p = vs["GATE"]["probs"]
            t, dlt = taus[m]
            s = sorted(p, reverse=True) + [0.0]
            passes = max(range(len(p)), key=lambda i: p[i]) == 0 and s[0] >= t and s[0] - s[1] >= dlt
        for v in ("P-a", "S0", "V2"):
            if v not in vs:
                continue
            for mode in ("V0", "V1"):
                acc, _ = accepted(vs[v].get("proposals"), it, b, mode)
                for gate_on in ((False, True) if passes is not None else (False,)):
                    a = acc if (not gate_on or passes) else set()
                    k = (m, g, v, mode, "gate" if gate_on else "-")
                    tab[k]["n"] += 1
                    if g == "OOS":
                        tab[k]["forced_fit"] += bool(a)
                    else:
                        tab[k]["exact"] += a == refs
                        tab[k]["accept_wrong"] += bool(a - refs)
                        tab[k]["extra_queries"] += max(0, len(a) - len(refs)) if g == "PARA" else 0
    out = []
    for k, c in sorted(tab.items()):
        m, g, v, mode, gate_on = k
        x = c["forced_fit"] if g == "OOS" else c["exact"]
        out.append({"model": m, "set": g, "variant": v, "validator": mode, "gate": gate_on, "n": c["n"],
                    ("forced_fit" if g == "OOS" else "exact"): x, "wilson95": wilson(x, c["n"]), "accept_wrong": c["accept_wrong"],
                    "extra_queries": c["extra_queries"]})
    return out


def rerun_tables():
    run = TASK / "rerun128"
    if not (run / "outcomes.jsonl").exists():
        return None
    from ..stage128 import analyze128 as A128
    recs = A128.evaluate(run, "data/MA_SAMPLE_128.jsonl", list(MODELS))
    prim = A128.primary(recs, list(MODELS))
    lad = A128.ladder_table(recs, list(MODELS))
    trunc = Counter()
    for r in read_jsonl(run / "outcomes.jsonl"):
        if r["family"] in ("text", "typed") and r["agent"] in ("retriever", "renderer"):
            trunc[(r["model"], r["family"], r["agent"], "calls")] += len(r.get("call_kinds") or [])
            trunc[(r["model"], r["family"], r["agent"], "truncated")] += (r.get("call_kinds") or []).count("TRUNCATED")
    det = None
    if (TASK / "rerun128_det/outcomes.jsonl").exists():
        sealed = {(r["family"], r["agent"], r["fault"], r["model"], r["nl_id"]): r["output"] for r in read_jsonl(TASK128 / "main_ma/outcomes.jsonl")}
        chosen = json.loads((TASK / "rerun128_det/DETERMINISM_CASES.json").read_text())
        same = diff = 0
        for r in read_jsonl(TASK / "rerun128_det/outcomes.jsonl"):
            k = (r["family"], r["agent"], r["fault"], r["model"], r["nl_id"])
            if r["family"] == "text" and r["nl_id"] in chosen.get(r["model"], []) and k in sealed:
                if json.dumps(sealed[k], sort_keys=True) == json.dumps(r["output"], sort_keys=True):
                    same += 1
                else:
                    diff += 1
        det = {"same": same, "different": diff}
    return {"primary": prim, "ladder": {"|".join(map(str, k)): v for k, v in lad.items()},
            "truncation": {"|".join(k): v for k, v in trunc.items()}, "determinism": det}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="main_dict")
    ap.add_argument("--dev", action="store_true")
    a = ap.parse_args()
    out = TASK / "analysis"
    if a.dev:
        da = dict_analysis(a.run, dev=True)
        ex = exploratory(a.run, dev=True)
        write_json(TASK / a.run / "DICT_DEV_SMOKE_129.json", {"created_at_utc": utc(), "effect": da["effect"], "unresolved": da["unresolved"], "exploratory": ex})
        print(json.dumps(da["effect"], indent=1))
        for r in ex:
            print(r)
        return
    da = dict_analysis(a.run)
    dec = decide(da["effect"], {k: v for k, v in da["safety"].items() if k != "MA-UIR E1 reach (128a, V1 at L4a/L5)"} |
                 {"MA-UIR E1 reach (128a, V1 at L4a/L5)": {m: {"V1_minus_V0": v["V1_minus_V0"]} for m, v in da["safety"]["MA-UIR E1 reach (128a, V1 at L4a/L5)"].items()}})
    ex = exploratory(a.run)
    rr = rerun_tables()
    write_json(out / "DICT_129.json", {"created_at_utc": utc(), "effect": da["effect"], "safety": da["safety"], "unresolved": da["unresolved"],
                                       "increases": da["increases"], "decision": dec, "exploratory": ex})
    if rr:
        write_json(out / "RERUN_128_COMPLETE_129.json", rr)
    print(json.dumps({"effect": da["effect"], "decision": dec}, indent=1)[:3000])


if __name__ == "__main__":
    main()
