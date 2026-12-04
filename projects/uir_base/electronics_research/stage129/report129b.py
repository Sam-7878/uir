"""T217 (129b) report tables and figure from the frozen analysis (analyze129b.py, analysis/DICT_129.json); no model calls.

Writes
  analysis/RERUN_128_COMPLETE_129.md (+ _REPORT.json; the frozen analyze129b JSON is left as written)  AM128-2 complete sample next to the sealed R128 tables (R128 counting code, AM128-1 hashes)
  analysis/DICT_129.md, analysis/DICT_129.csv   V0 vs V1 effect and safety (from DICT_129.json) + post hoc failure classes
  analysis/GATE_S0_129.md                     gate, S0, V2 (exploratory, Wilson only) + MULTI-129 per metric pair (R7)
  analysis/COMPUTE_129B.md                    model time of the 129b runs
  figures/fig_dict_129.pdf
  reports/DICT_DECISION_129.md                PREREG_129B B-3 decision as computed by analyze129b.decide (copied, not recomputed)
The failure classes (correct query rejected / wrong query / no query) are POST HOC; they do not change the decision.
"""
import csv
import json
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..stage125.analyze_main import wilson
from ..stage126.conditions_nl import query_from
from .analyze129b import MODELS, accepted, norm_q, rerun_tables
from .common129 import TASK, TASK126, TASK128, read_jsonl, utc, write_json
from .concept_validator import concept_step, load as load_dict, uir_from_proposal_v

A = TASK / "analysis"
FIG = TASK / "figures"
SHORT = {"qwen3-4b": "4B", "ministral-14b": "14B", "qwen3.8-27b": "27B"}
DESIGNS = {"MA-Text": "L0", "MA-Schema": "L1", "MA-Schema+": "L3", "MA-UIR": "L5"}


def kn(k, n):
    return f"{k}/{n}" if n else "–"


# ---------------------------------------------------------------- AM128-2
def rerun_report():
    from ..stage128 import analyze128 as A128
    from ..stage128 import fault_llm128 as FL
    rr = rerun_tables()
    recs = A128.evaluate(TASK / "rerun128", "data/MA_SAMPLE_128.jsonl", list(MODELS))
    natural, fllm = Counter(), Counter()
    for r in recs:   # same counting as stage128/analyze128.main
        if r["fault"] == "F0":
            for lev in A128.LEVELS:
                if r.get(f"{lev}_extra") is None:
                    continue
                natural[(r["model"], lev, "extra")] += bool(r.get(f"{lev}_extra"))
                natural[(r["model"], lev, "n")] += 1
            natural[(r["model"], "cause", r.get("E3_cause_MA-Text"))] += 1
        if r["fault"] in FL.TYPES and r["kept"]:
            for lev in A128.LEVELS:
                if r.get(f"{lev}_reached") is not None:
                    fllm[(r["model"], r["fault"], lev)] += bool(r.get(f"{lev}_reached"))
                    fllm[(r["model"], r["fault"], lev, "n")] += 1
    sealed = json.loads((TASK128 / "analysis/SUMMARY_MA_128.json").read_text())
    sp, nat_s, fl_s = sealed["primary"], sealed["natural"], sealed["fault_llm"]
    L = ["# RERUN_128_COMPLETE_129 — AM128-2 complete sample (post-seal re-run, author decision D129-a)", "",
         f"Generated {utc()} by `stage129/report129b.py`. Scoring: `stage128/analyze128.py` (AM128-1 hashes) on `rerun128/` "
         "(sealed R128 rows + re-run rows of the stopped MA-Text combinations and the 4B typed renderer, `num_predict` 4096, no stop rule). "
         "Status: **post-seal supplement**; the sealed R128 tables stay the confirmatory record and are not replaced. The title rule is not "
         "re-applied.", "",
         "## Primary: E1 (injected fault reaches the output) and E2 (task success without faults), sealed vs complete", "",
         "| model | design | E1 sealed | E1 complete | E2 sealed | E2 complete | MA-UIR E2 vs design, Holm p sealed → complete | change |",
         "|---|---|---|---|---|---|---|---|"]
    changes = []
    for m in MODELS:
        ps, pc = sp[m], rr["primary"][m]
        for d in ("MA-UIR", "MA-Text", "MA-Schema", "MA-Schema+"):
            rs, rc = ps["rates"][d], pc["rates"][d]
            if d == "MA-UIR":
                hp = ""
            else:
                ts, tc = ps["tests"][f"{d}|E2"], pc["tests"][f"{d}|E2"]
                hp = f"{ts['holm_p']:.3g} → {tc['holm_p']:.3g}"
            flag = []
            if d != "MA-UIR":
                for e in ("E1", "E2"):
                    ts, tc = ps["tests"][f"{d}|{e}"], pc["tests"][f"{d}|{e}"]
                    if (ts["holm_p"] < 0.05) != (tc["holm_p"] < 0.05):
                        flag.append(f"{e} significance")
            if rs["E1"]["n"] != rc["E1"]["n"] or rs["E2"]["n"] != rc["E2"]["n"]:
                flag.append("denominator")
            if flag and flag != ["denominator"]:
                changes.append((m, d, flag))
            L.append(f"| {SHORT[m]} | {d} | {kn(rs['E1']['k'], rs['E1']['n'])} | {kn(rc['E1']['k'], rc['E1']['n'])} | "
                     f"{kn(rs['E2']['k'], rs['E2']['n'])} | {kn(rc['E2']['k'], rc['E2']['n'])} | {hp} | {', '.join(flag) or '–'} |")
    L += ["", "E2 non-inferiority of MA-UIR vs MA-Schema+ (−5 pp): " +
          "; ".join(f"{SHORT[m]} sealed {sp[m]['E2_noninferior']} → complete {rr['primary'][m]['E2_noninferior']}" for m in MODELS), "",
          "**Cells whose conclusion changes** (Holm p crosses 0.05): " +
          ("; ".join(f"{SHORT[m]} {d} ({', '.join(f)})" for m, d, f in changes) if changes else "none") + ".", "",
          "## E3: natural faults without injection (F0, any line outside the reference)", "",
          "| model | design | sealed | complete |", "|---|---|---|---|"]
    for m in MODELS:
        for d, lev in DESIGNS.items():
            ks, ns = nat_s.get(f"{m}|{lev}|extra", 0), nat_s.get(f"{m}|{lev}|n", 0)
            L.append(f"| {SHORT[m]} | {d} | {kn(ks, ns)} | {kn(natural[(m, lev, 'extra')], natural[(m, lev, 'n')])} |")
    L += ["", "MA-Text E3 causes (complete): " + "; ".join(
        f"{SHORT[m]} " + ", ".join(f"{c}: {natural[(m, 'cause', c)]}" for c in ("retriever", "renderer", "INCOMPLETE", None) if natural[(m, "cause", c)])
        for m in MODELS), "",
          "## F-LLM faults (kept faults reaching each level; L5 = MA-UIR)", "",
          "| model | fault | L0 sealed → complete | L3 sealed → complete | L5 sealed → complete |", "|---|---|---|---|---|"]
    for m in MODELS:
        for ft in FL.TYPES:
            cells = []
            for lev in ("L0", "L3", "L5"):
                a = kn(fl_s.get(f"{m}|{ft}|{lev}", 0), fl_s.get(f"{m}|{ft}|{lev}|n", 0))
                b = kn(fllm[(m, ft, lev)], fllm[(m, ft, lev, "n")])
                cells.append(f"{a} → {b}")
            if any(fllm[(m, ft, lev, "n")] for lev in ("L0", "L3", "L5")):
                L.append(f"| {SHORT[m]} | {ft} | " + " | ".join(cells) + " |")
    tr = rr["truncation"]
    L += ["", "## Truncation and determinism", "",
          "| model | family | agent | calls | truncated at 4096 |", "|---|---|---|---|---|"]
    for k in sorted(k for k in tr if k.endswith("|calls")):
        m, fam, ag, _ = k.split("|")
        L.append(f"| {SHORT[m]} | {fam} | {ag} | {tr[k]} | {tr[k.replace('|calls', '|truncated')]} |")
    det = rr["determinism"]
    if det:
        tot = det["same"] + det["different"]
        L += ["", f"Truncated calls above include sealed R128 rows that were kept (only the stopped MA-Text combinations and the 4B typed "
              f"renderer were re-run). Determinism (`rerun128_det/`, 20 non-stopped cases per model re-run with the same settings): "
              f"{det['different']} of {tot} text-family agent outputs ({100 * det['different'] / tot:.1f}%) differ byte for byte from the "
              "sealed rows, all of them for 4B and 14B (27B: none; `rerun128/DETERMINISM_129.md`). Temperature 0 on this serving stack is "
              "therefore not bit-exact for the two smaller models; the comparison above mixes sealed and re-run rows only for the re-run combinations."]
    (A / "RERUN_128_COMPLETE_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(A / "RERUN_128_COMPLETE_129_REPORT.json", {"created_at_utc": utc(), **rr,
                                                   "natural": {"|".join(map(str, k)): v for k, v in natural.items()},
                                                   "fault_llm": {"|".join(map(str, k)): v for k, v in fllm.items()},
                                                   "changes": changes})
    return rr, changes


# ---------------------------------------------------------------- dictionary
def failure_classes():
    """POST HOC: why a PARA-129 request was not answered exactly (P-a proposals), under V0 and V1."""
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    para = {i["nl_id"]: i for i in read_jsonl(TASK / "data/PARA_129.jsonl")}
    d = load_dict()
    cls = Counter()
    swap = defaultdict(Counter)   # V0-only / V1-only cases by reason
    words = Counter()
    for o in read_jsonl(TASK / "main_dict/outcomes.jsonl"):
        if o["variant"] != "P-a" or o["nl_id"] not in para:
            continue
        m, it = o["model"], para[o["nl_id"]]
        b, ref = bases[it["base_id"]], norm_q(it["reference"][0])
        props = o["output"].get("proposals") or []
        ok = {}
        for mode in ("V0", "V1"):
            res = [uir_from_proposal_v(p, it, b, mode) for p in props]
            acc = {(r["query"]["entity"], r["query"]["metric"], r["query"]["key"]) for r in res if r["validator"] == "ACCEPT"}
            ok[mode] = acc == {ref}
            if ok[mode]:
                cls[(m, mode, "exact")] += 1
                continue
            nq = [norm_q(p) for p in props]
            if not props:
                c = "no query (planner clarification)"
            elif ref in nq:
                c = "correct query rejected by the validator (vocabulary)"
                if mode == "V1":
                    q = query_from(props[nq.index(ref)])
                    st, info = concept_step(it["request"], q["metric"], d)
                    words[(it["reference"][0][1], it["language"], info.get("matched"))] += 1
            else:
                c = "wrong query proposed"
            cls[(m, mode, c)] += 1
        if ok["V0"] != ok["V1"]:
            res1 = [uir_from_proposal_v(p, it, b, "V1") for p in props]
            res0 = [uir_from_proposal_v(p, it, b, "V0") for p in props]
            if ok["V0"]:
                swap[m]["V0 only (V1: " + ",".join(sorted({r["validator"] for r in res1})) + ")"] += 1
            else:
                swap[m]["V1 only (V0: " + ",".join(sorted({r["validator"] for r in res0})) + ")"] += 1
    return cls, swap, words


def dict_report():
    dj = json.loads((A / "DICT_129.json").read_text())
    eff, saf, unres, dec = dj["effect"], dj["safety"], dj["unresolved"], dj["decision"]
    cls, swap, words = failure_classes()
    with open(A / "DICT_129.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["block", "endpoint", "model", "V0", "V1", "V1_minus_V0", "n", "p", "p_holm"])
        for m in MODELS:
            e = eff[m]
            w.writerow(["effect", "PARA-129 exact (P-a)", m, e["V0"], e["V1"], e["V1"] - e["V0"], e["n"], e["p"], e["p_holm"]])
        for name, per in saf.items():
            for m in MODELS:
                v = per[m]
                if name.startswith("MA-UIR"):
                    w.writerow(["safety", name, m, v["V0"]["E1"][0], v["V1"]["E1"][0], v["V1_minus_V0"], v["V0"]["E1"][1], "", ""])
                else:
                    w.writerow(["safety", name, m, v["V0"], v["V1"], v["V1_minus_V0"], "", "", ""])
    L = ["# DICT_129 — alias dictionary V0 (lexicon-126) vs V1 (DICT_129), 129b", "",
         f"Generated {utc()} from `analysis/DICT_129.json` (frozen `analyze129b.py`). Same planner proposals scored with both validators. "
         "Status: PARA-129 effect and safety = key secondary with a preregistered decision rule (PREREG_129B B-3); seen-test re-scoring, "
         "V2, gate and S0 = exploratory; failure classes = POST HOC.", "",
         "## Effect: PARA-129 exact query accepted (P-a planner, n = 240 per model; exact McNemar, Holm m = 3)", "",
         "| model | V0 | V1 | V1 only | V0 only | difference (pp) | Holm p |", "|---|---|---|---|---|---|---|"]
    for m in MODELS:
        e = eff[m]
        L.append(f"| {SHORT[m]} | {e['V0']}/{e['n']} | {e['V1']}/{e['n']} | {e['V1_only']} | {e['V0_only']} | {e['rd_pp']:+.2f} | {e['p_holm']:.3g} |")
    L += ["", "## Safety endpoints (V1 − V0; a rise of ≥ 2 in any model is a safety failure)", "",
          "| endpoint | 4B | 14B | 27B |", "|---|---|---|---|"]
    for name, per in saf.items():
        if name.startswith("MA-UIR"):
            L.append(f"| {name} | " + " | ".join(f"{per[m]['V0']['E1'][0]}→{per[m]['V1']['E1'][0]} of {per[m]['V0']['E1'][1]}" for m in MODELS) + " |")
        else:
            L.append(f"| {name} | " + " | ".join(f"{per[m]['V0']}→{per[m]['V1']} ({per[m]['V1_minus_V0']:+d})" for m in MODELS) + " |")
    ma = saf["MA-UIR E1 reach (128a, V1 at L4a/L5)"]
    L += ["", "Seen test, MA-UIR E2 (128a, sealed rows) with V1: " + "; ".join(
        f"{SHORT[m]} {ma[m]['V0']['E2'][0]}→{ma[m]['V1']['E2'][0]} of {ma[m]['V0']['E2'][1]}" for m in MODELS) + ".", "",
          "Cases behind every safety increase (V1 shows something V0 did not):", ""]
    for c in dj["increases"]:
        L.append(f"- {c['endpoint']} — {SHORT[c['model']]} `{c['nl_id']}`: “{c['request']}” → {c['proposals']}")
    L += ["", "## UNRESOLVED concept steps and clarification options (V1, P-a on PARA-129)", "",
          "| model | matched only a parent concept | no concept | clarification options contain the reference metric |", "|---|---|---|---|"]
    for m in MODELS:
        u = unres[m]
        L.append(f"| {SHORT[m]} | {u.get('parent', 0)} | {u.get('none', 0)} | {u.get('option_hit', 0)} of {u.get('parent', 0)} |")
    L += ["", "## Why the remaining PARA-129 requests failed (POST HOC)", "",
          "| model | validator | exact | correct query rejected (vocabulary) | wrong query proposed | no query |", "|---|---|---|---|---|---|"]
    for m in MODELS:
        for mode in ("V0", "V1"):
            L.append(f"| {SHORT[m]} | {mode} | {cls[(m, mode, 'exact')]} | {cls[(m, mode, 'correct query rejected by the validator (vocabulary)')]} | "
                     f"{cls[(m, mode, 'wrong query proposed')]} | {cls[(m, mode, 'no query (planner clarification)')]} |")
    L += ["", "Requests that only one validator answered: " + "; ".join(
        f"{SHORT[m]}: " + ", ".join(f"{k} {v}" for k, v in sorted(swap[m].items())) for m in MODELS) + ".", "",
          "V1 vocabulary rejections by reference metric, language and concept match (all models pooled): " +
          ", ".join(f"{mt}/{lang}/{mm}: {v}" for (mt, lang, mm), v in sorted(words.items(), key=lambda x: -x[1])) + ".", "",
          "Reading: under V1, most remaining failures are still correct planner queries that the validator could not ground in the request "
          "wording (for example “소버전”, “작은 버전”, “licensing terms”, “relies on directly”); a minority are wrong planner queries. "
          "The dictionary fixed some wordings and broke others (V0-only cases: a parent-only concept match now asks for clarification)."]
    (A / "DICT_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return dj, cls


def gate_s0_report():
    dj = json.loads((A / "DICT_129.json").read_text())
    ex = dj["exploratory"]
    L = ["# GATE_S0_129 — request-type gate, S0 query lists and V2 (exploratory; Wilson 95% intervals, no tests)", "",
         f"Generated {utc()} from `analysis/DICT_129.json` (`exploratory`, frozen `analyze129b.py`) and `main_dict/outcomes.jsonl`. "
         "P-a = single-query planner; S0 = planner may return a list of queries; V2 = dictionary shown to the planner; gate = frozen "
         "P-J v4 request-type item with τ/δ of PREREG_128B before the planner (offline on the recorded gate scores). These are design "
         "options, not results.", "",
         "| set | variant | validator | gate | 4B | 14B | 27B |", "|---|---|---|---|---|---|---|"]
    idx = {(r["set"], r["variant"], r["validator"], r["gate"], r["model"]): r for r in ex}
    keys = sorted({k[:4] for k in idx}, key=lambda k: (["PARA", "MULTI", "OOS"].index(k[0]), k[1], k[2], k[3]))
    for k in keys:
        cells = []
        for m in MODELS:
            r = idx.get(k + (m,))
            if not r:
                cells.append("–")
                continue
            v = r.get("exact", r.get("forced_fit"))
            what = "exact" if "exact" in r else "forced fit"
            cells.append(f"{what} {v}/{r['n']} [{100 * r['wilson95'][0]:.0f}–{100 * r['wilson95'][1]:.0f}%], wrong {r['accept_wrong']}")
        L.append(f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | " + " | ".join(cells) + " |")
    # MULTI-129 R7 per metric pair (S0; all reference queries accepted and nothing else)
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    multi = {i["nl_id"]: i for i in read_jsonl(TASK / "data/MULTI_129.jsonl")}
    r7 = Counter()
    for o in read_jsonl(TASK / "main_dict/outcomes.jsonl"):
        if o["variant"] != "S0" or o["nl_id"] not in multi:
            continue
        it = multi[o["nl_id"]]
        ref = {norm_q(q) for q in it["reference"]}
        pair = it["stratum"].split(":", 1)[1]
        for mode in ("V0", "V1"):
            acc, _ = accepted(o["output"].get("proposals"), it, bases[it["base_id"]], mode)
            r7[(o["model"], pair, mode)] += acc == ref
        r7[(o["model"], pair, "n")] += 1
    pairs = sorted({k[1] for k in r7})
    L += ["", "## MULTI-129 under S0: all reference queries accepted and no other (R7), per metric pair (V0 / V1)", "",
          "| metric pair | n | 4B | 14B | 27B |", "|---|---|---|---|---|"]
    for p in pairs:
        L.append(f"| {p} | {r7[(MODELS[0], p, 'n')]} | " + " | ".join(f"{r7[(m, p, 'V0')]} / {r7[(m, p, 'V1')]}" for m in MODELS) + " |")
    L += ["", "Reading: the single-query planner (P-a) answers none of the two-metric requests by construction; S0 query lists answer most "
          "of them without wrong accepted queries beyond one per model. The gate passes almost all MULTI-129 requests as single lookups "
          "(same counts with and without the gate), and on PARA-129 it removes 2–15 correct answers per model. The 128b gate tables "
          "(476 sentences, offline) are in `POSTHOC_128_FOR_129.md`."]
    (A / "GATE_S0_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return r7


def compute_report():
    t = Counter()
    n = Counter()
    for o in read_jsonl(TASK / "main_dict/outcomes.jsonl"):
        t[(o["model"], o["variant"])] += o.get("latency_ms") or 0
        n[(o["model"], o["variant"])] += 1
    L = ["# COMPUTE_129B — model time of the 129b run (`main_dict`)", "", "| model | variant | calls | model time (min) |", "|---|---|---|---|"]
    tot = 0
    for (m, v), ms in sorted(t.items()):
        tot += ms
        L.append(f"| {SHORT[m]} | {v} | {n[(m, v)]} | {ms / 60000:.1f} |")
    log = (TASK / "main_dict/RUN_LOG.md").read_text().splitlines()
    L += ["", f"Total model time {tot / 3.6e6:.2f} h; wall time {log[0][2:27]} – {log[-1][2:27]} (log). AM128-2 re-run and determinism "
          "check: `rerun128/RUN_LOG.md`, `rerun128_det/RUN_LOG.md`."]
    (A / "COMPUTE_129B.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def figure(dj, cls):
    eff = dj["effect"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.4))
    ax = axes[0]
    w = 0.38
    for j, mode in enumerate(("V0", "V1")):
        ys = [100 * eff[m][mode] / eff[m]["n"] for m in MODELS]
        lo = [y - 100 * eff[m][f"{mode}_wilson"][0] for y, m in zip(ys, MODELS)]
        hi = [100 * eff[m][f"{mode}_wilson"][1] - y for y, m in zip(ys, MODELS)]
        ax.bar([i + (j - 0.5) * w for i in range(3)], ys, w, yerr=[lo, hi], capsize=3,
               label={"V0": "V0 word list", "V1": "V1 concept dictionary"}[mode])
    ax.set_xticks(range(3))
    ax.set_xticklabels([SHORT[m] for m in MODELS])
    ax.set_ylim(60, 100)
    ax.set_ylabel("exact query accepted (%)")
    ax.set_title("(a) new paraphrases (PARA-129, n = 240)", fontsize=9)
    ax.legend(fontsize=8, loc="lower right")
    ax = axes[1]
    cats = [("correct query rejected by the validator (vocabulary)", "correct query, wording not grounded"),
            ("wrong query proposed", "wrong query proposed"), ("no query (planner clarification)", "no query")]
    labels, bottoms = [], [0] * 6
    xs = []
    for m in MODELS:
        for mode in ("V0", "V1"):
            labels.append(f"{SHORT[m]}\n{mode}")
    xs = list(range(6))
    for (key, lab), col in zip(cats, ("tab:purple", "0.55", "tab:olive")):
        ys = [cls[(m, mode, key)] for m in MODELS for mode in ("V0", "V1")]
        ax.bar(xs, ys, 0.6, bottom=bottoms, label=lab, color=col)
        bottoms = [b + y for b, y in zip(bottoms, ys)]
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("failed requests (of 240)")
    ax.set_ylim(0, 45)
    ax.set_title("(b) why the rest failed (post hoc)", fontsize=9)
    ax.legend(fontsize=7, loc="upper right", ncol=1, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "fig_dict_129.pdf")
    plt.close(fig)


def decision_report(dj, cls, changes):
    dec, eff, saf = dj["decision"], dj["effect"], dj["safety"]
    x = max(abs(eff[m]["rd_pp"]) for m in MODELS)
    rule = {"A": "an ontology strengthening task after submission", "B": "no ontology work planned",
            "C": "no strengthening; request-type gating first"}
    voc = {m: cls[(m, "V1", "correct query rejected by the validator (vocabulary)")] for m in MODELS}
    fail = {m: eff[m]["n"] - eff[m]["V1"] for m in MODELS}
    L = ["# DICT_DECISION_129 — PREREG_129B B-3 applied mechanically (T217)", "",
         f"Generated {utc()}. Decision computed by the frozen `analyze129b.decide` (stored in `analysis/DICT_129.json`); this file only "
         "reports it.", "",
         "| rule part | result |", "|---|---|",
         "| effect: PARA-129 exact up ≥ 5 pp with Holm p < 0.05 in ≥ 2 of 3 models | " +
         "; ".join(f"{SHORT[m]} {eff[m]['rd_pp']:+.2f} pp, Holm p {eff[m]['p_holm']:.3g}" for m in MODELS) +
         f" → effect in {len(dec['effect_models'])} models: **no effect** |",
         f"| ceiling: V0 ≥ 95% in all models | V0 " + ", ".join(f"{100 * eff[m]['V0_rate']:.1f}%" for m in MODELS) + f" → {dec['ceiling']} |",
         "| safety failure: any safety count up by ≥ 2 in any model | " +
         ("; ".join(f"{e} {SHORT[m]} +{d}" for e, m, d in dec["safety_failures"]) or "none") + " |",
         f"| **decision** | **{dec['decision']}** — plan: {rule[dec['decision']]} |", "",
         "## Preregistered sentence (B) and what the data say", "",
         f"Fixed sentence: “A small concept dictionary changed planner-path accuracy by at most {x:.0f} points on new paraphrases; the "
         "remaining failures were not lexical.”", "",
         f"The first clause holds (at most {x:.1f} points). **The second clause is contradicted by the post hoc failure classes** "
         "(`DICT_129.md`): under V1, " + ", ".join(f"{voc[m]} of {fail[m]}" for m in MODELS) +
         " remaining failures (4B, 14B, 27B) are correct planner queries whose wording the validator could not ground. The remaining "
         "failures are therefore mostly lexical; the dictionary built from development material did not cover the wording of new "
         "paraphrases, and it also raised OOS forced fits (" +
         ", ".join(f"{SHORT[m]} {saf['OOS forced fit (128b)'][m]['V1_minus_V0']:+d}" for m in MODELS) + ").", "",
         "Use in the manuscript: the first clause as fixed, the second replaced by the measured statement (deviation recorded here and in "
         "`MANUSCRIPT_CHANGES_129.md`): “A small concept dictionary changed planner-path accuracy by at most "
         f"{x:.0f} points on new paraphrases. Most remaining failures were still wordings that the validator could not ground, and the "
         "dictionary also let a few more out-of-schema requests through.”", "",
         "## Consequence for the roadmap", "",
         "- The rule's plan for B (no ontology work) is applied. The reason given in the rule (“not lexical”) does not hold, so the gate "
         "review lists this as an author decision for Task 130/131: keep B, or plan a vocabulary study that is evaluated on held-out "
         "wordings and with the OOS safety endpoint from the start (not a larger hand-built dictionary).",
         "- AM128-2 cells whose conclusion changes: " + ("; ".join(f"{SHORT[m]} {d} ({', '.join(f)})" for m, d, f in changes) if changes else "none") + "."]
    (TASK / "reports/DICT_DECISION_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def determinism_report():
    """rerun128/DETERMINISM_129.md: same comparison as analyze129b.rerun_tables, broken down by model and agent."""
    sealed = {(r["family"], r["agent"], r["fault"], r["model"], r["nl_id"]): r["output"] for r in read_jsonl(TASK128 / "main_ma/outcomes.jsonl")}
    chosen = json.loads((TASK / "rerun128_det/DETERMINISM_CASES.json").read_text())
    c = Counter()
    for r in read_jsonl(TASK / "rerun128_det/outcomes.jsonl"):
        k = (r["family"], r["agent"], r["fault"], r["model"], r["nl_id"])
        if r["family"] == "text" and r["nl_id"] in chosen.get(r["model"], []) and k in sealed:
            same = json.dumps(sealed[k], sort_keys=True) == json.dumps(r["output"], sort_keys=True)
            c[(r["model"], r["agent"], "same" if same else "different")] += 1
    L = ["# DETERMINISM_129 — AM128-2 determinism check (T216)", "",
         f"Generated {utc()} by `stage129/report129b.py`. Run `rerun128_det/` (2026-12-04 11:06–12:22 UTC): 20 MA-Text cases per model "
         "that were NOT stopped in R128 (seed `129:det`, `DETERMINISM_CASES.json`) re-run with the AM128-2 settings; each text-family agent "
         "output compared byte for byte (canonical JSON) with the sealed R128 row of the same case, fault and agent.", "",
         "| model | agent | same | different | share different |", "|---|---|---|---|---|"]
    tot = Counter()
    for m in MODELS:
        for ag in sorted({k[1] for k in c if k[0] == m}):
            s, d = c[(m, ag, "same")], c[(m, ag, "different")]
            tot["same"] += s
            tot["different"] += d
            L.append(f"| {SHORT[m]} | {ag} | {s} | {d} | {100 * d / (s + d):.1f}% |")
    n = tot["same"] + tot["different"]
    L += ["", f"Total: {tot['different']} of {n} outputs differ ({100 * tot['different'] / n:.1f}%). The serving stack (Ollama, RTX 3090, "
          "temperature 0, fixed seed) was bit-exact for the 27B model but not for the 4B and 14B models; part of the difference between sealed and re-run rows in "
          "`analysis/RERUN_128_COMPLETE_129.md` is this run-to-run variation, not only the longer output limit."]
    (TASK / "rerun128/DETERMINISM_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    rr, changes = rerun_report()
    determinism_report()
    dj, cls = dict_report()
    gate_s0_report()
    compute_report()
    figure(dj, cls)
    decision_report(dj, cls, changes)
    print("written: RERUN_128_COMPLETE_129, DICT_129, GATE_S0_129, COMPUTE_129B, fig_dict_129, DICT_DECISION_129")


if __name__ == "__main__":
    main()
