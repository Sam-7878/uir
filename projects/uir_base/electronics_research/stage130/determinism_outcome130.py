"""T224 (POST HOC, CPU only, no new model call): does the run-to-run byte variation of Task 129 `rerun128_det/` change scored outcomes?

Inputs: R129 `rerun128_det/` (20 MA-Text cases per model re-run with the AM128-2 settings; DETERMINISM_CASES.json) and the sealed
R128 `main_ma/` rows of the same cases. Three levels:
  1. bytes      every text-family agent output, canonical JSON (reproduces rerun128/DETERMINISM_129.md)
  2. planner    the free-text planner instruction (MA-Text has no typed query): identical after case/whitespace normalization, and
                the same set of catalog package names mentioned (stage126 name variants, whole-token grounding)
  3. outcome    the frozen R128 scorer (stage128/analyze128.evaluate, AM128-1) on both stores: MA-Text (L0) E1 reach for every
                applicable fault, E2 task success (F0, permitted cases), E3 any line outside the reference (F0)
Writes analysis/DETERMINISM_OUTCOME_130.md/.json. Sealed tables are not changed.
"""
import json
import re
from collections import Counter

from ..stage126.common import TASK as TASK126
from ..stage126.lexicon import grounded, name_variants
from ..stage128 import analyze128 as A128
from .common130 import MODELS, SHORT, TASK, TASK128, TASK129, read_jsonl, utc, write_json


def norm_text(v):
    return re.sub(r"\s+", " ", json.dumps(v, ensure_ascii=False, sort_keys=True).lower()).strip()


def main():
    chosen = json.loads((TASK129 / "rerun128_det/DETERMINISM_CASES.json").read_text())
    sealed = {(r["family"], r["agent"], r["fault"], r["model"], r["nl_id"]): r["output"] for r in read_jsonl(TASK128 / "main_ma/outcomes.jsonl")}
    items = {i["nl_id"]: i for i in read_jsonl(TASK128 / "data/MA_SAMPLE_128.jsonl")}
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    c = Counter()
    diffs = []
    for r in read_jsonl(TASK129 / "rerun128_det/outcomes.jsonl"):
        k = (r["family"], r["agent"], r["fault"], r["model"], r["nl_id"])
        if r["family"] != "text" or r["nl_id"] not in chosen.get(r["model"], []) or k not in sealed:
            continue
        m, ag = r["model"], r["agent"]
        same = json.dumps(sealed[k], sort_keys=True) == json.dumps(r["output"], sort_keys=True)
        c[(m, ag, "bytes_n")] += 1
        c[(m, ag, "bytes_same")] += same
        if ag == "planner":
            c[(m, "planner_n")] += 1
            c[(m, "planner_text_same")] += norm_text(sealed[k]) == norm_text(r["output"])
            ents = {f["entity"] for f in bases[items[r["nl_id"]]["base_id"]]["source"]["facts"]}

            def named(v):
                t = norm_text(v)
                return {e for e in ents if any(grounded(t, x) for x in name_variants(e))}
            c[(m, "planner_names_same")] += named(sealed[k]) == named(r["output"])
            if not same:
                diffs.append({"model": m, "agent": ag, "fault": r["fault"], "nl_id": r["nl_id"],
                              "sealed": str(sealed[k])[:160], "rerun": str(r["output"])[:160]})
    # outcome level with the frozen R128 scorer
    rec_s = {(x["model"], x["nl_id"], x["fault"]): x for x in A128.evaluate(TASK128 / "main_ma", "data/MA_SAMPLE_128.jsonl", list(MODELS))}
    rec_r = {(x["model"], x["nl_id"], x["fault"]): x for x in A128.evaluate(TASK129 / "rerun128_det", "data/MA_SAMPLE_128.jsonl", list(MODELS))}
    changed = []
    for (m, nl, ft), a in rec_s.items():
        if nl not in chosen.get(m, []):
            continue
        b = rec_r.get((m, nl, ft))
        if b is None:
            continue
        for name, key, cond in (("E1", "L0_reached", ft not in ("F0", "F4c")), ("E2", "L0_tsr", ft == "F0" and a.get("population") == "P1"),
                                ("E3", "L0_extra", ft == "F0")):
            if not cond:
                continue
            va, vb = a.get(key), b.get(key)
            if va is None or vb is None:
                c[(m, name, "incomplete")] += 1
                continue
            c[(m, name, "n")] += 1
            c[(m, name, "same")] += bool(va) == bool(vb)
            if bool(va) != bool(vb):
                changed.append({"model": m, "nl_id": nl, "fault": ft, "endpoint": name, "sealed": bool(va), "rerun": bool(vb)})
    agents = sorted({k[1] for k in c if len(k) == 3 and k[2] == "bytes_n"})
    L = ["# DETERMINISM_OUTCOME_130 — byte, planner and scored-outcome agreement of the AM128-2 determinism re-run (T224, POST HOC)", "",
         f"Generated {utc()} by `stage130/determinism_outcome130.py`. Inputs: R129 `rerun128_det/` (20 MA-Text cases per model, settings of "
         "AM128-2) and the sealed R128 `main_ma/` rows of the same cases. No new model call; sealed tables unchanged.", "",
         "## 1. Bytes (text-family agent outputs, canonical JSON)", "",
         "| model | " + " | ".join(agents) + " | all |", "|---|" + "---|" * (len(agents) + 1)]
    for m in MODELS:
        tot_n = sum(c[(m, a, "bytes_n")] for a in agents)
        tot_d = tot_n - sum(c[(m, a, "bytes_same")] for a in agents)
        L.append(f"| {SHORT[m]} | " + " | ".join(f"{c[(m, a, 'bytes_n')] - c[(m, a, 'bytes_same')]}/{c[(m, a, 'bytes_n')]}" for a in agents)
                 + f" | {tot_d}/{tot_n} ({100 * tot_d / tot_n:.1f}%) |")
    L += ["", "Cells: outputs that differ / outputs compared.", "",
          "## 2. Planner (free-text instruction)", "",
          "| model | planner outputs | identical after normalization | same package names mentioned |", "|---|---|---|---|"]
    for m in MODELS:
        L.append(f"| {SHORT[m]} | {c[(m, 'planner_n')]} | {c[(m, 'planner_text_same')]} | {c[(m, 'planner_names_same')]} |")
    L += ["", "## 3. Scored outcome (frozen R128 scorer, MA-Text = L0)", "",
          "| model | E1 fault reached (applicable faults) | E2 task success (F0, permitted) | E3 line outside the reference (F0) |", "|---|---|---|---|"]
    for m in MODELS:
        L.append(f"| {SHORT[m]} | " + " | ".join(f"{c[(m, e, 'n')] - c[(m, e, 'same')]} of {c[(m, e, 'n')]} changed"
                                                 + (f" (+{c[(m, e, 'incomplete')]} without an L0 value in one store)" if c[(m, e, 'incomplete')] else "") for e in ("E1", "E2", "E3")) + " |")
    tn = sum(c[(m, e, "n")] for m in MODELS for e in ("E1", "E2", "E3"))
    td = tn - sum(c[(m, e, "same")] for m in MODELS for e in ("E1", "E2", "E3"))
    L += ["", f"Total: {td} of {tn} scored outcomes changed. Changed outcomes:", ""]
    L += [f"- {SHORT[x['model']]} `{x['nl_id']}` {x['fault']} {x['endpoint']}: sealed {x['sealed']} → re-run {x['rerun']}" for x in changed] or ["- none"]
    L += ["", "## Differing planner outputs (first 160 characters)", ""]
    L += [f"- {SHORT[x['model']]} `{x['nl_id']}` {x['fault']}: sealed “{x['sealed']}” / re-run “{x['rerun']}”" for x in diffs if x["agent"] == "planner"] or ["- none"]
    (TASK / "analysis/DETERMINISM_OUTCOME_130.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/DETERMINISM_OUTCOME_130.json", {"created_at_utc": utc(), "status": "POST HOC",
                                                              "counts": {"|".join(map(str, k)): v for k, v in c.items()},
                                                              "changed_outcomes": changed, "planner_diffs": [x for x in diffs if x["agent"] == "planner"],
                                                              "total_outcomes": tn, "total_changed": td})
    print("\n".join(L[:40]))


if __name__ == "__main__":
    main()
