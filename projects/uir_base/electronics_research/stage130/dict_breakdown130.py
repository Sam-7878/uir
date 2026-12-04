"""T222 (POST HOC, no new run): breakdown of the V1 vocabulary failures on PARA-129 (Task 129b, P-a planner proposals).

A "vocabulary failure" is a PARA-129 request whose proposal equals the reference query but the V1 validator did not accept it
(same classes as stage129/report129b.failure_classes). Each is split by the frozen concept step:
  parent  the request matched only a broader concept (e.g. 'version', 'dependency'); V1 asks for clarification and offers the
          children of that concept as options -> did the options contain the reference metric?
  none    no term of the concept or its parent occurs in the request (a word outside the dictionary)
Writes analysis/DICT_BREAKDOWN_130.md/.json. R129 files are only read; DICT_DECISION_129.md is not changed.
"""
import json
from collections import Counter

from ..stage126.common import TASK as TASK126
from ..stage126.conditions_nl import query_from
from ..stage129.analyze129b import norm_q
from ..stage129.concept_validator import concept_step, load as load_dict, uir_from_proposal_v
from .common130 import MODELS, SHORT, TASK, TASK129, read_jsonl, utc, write_json


def main():
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    para = {i["nl_id"]: i for i in read_jsonl(TASK129 / "data/PARA_129.jsonl")}
    d = load_dict()
    c, cases = Counter(), []
    for o in read_jsonl(TASK129 / "main_dict/outcomes.jsonl"):
        if o["variant"] != "P-a" or o["nl_id"] not in para:
            continue
        m, it = o["model"], para[o["nl_id"]]
        b, ref = bases[it["base_id"]], norm_q(it["reference"][0])
        props = o["output"].get("proposals") or []
        res = [uir_from_proposal_v(p, it, b, "V1") for p in props]
        acc = {(r["query"]["entity"], r["query"]["metric"], r["query"]["key"]) for r in res if r["validator"] == "ACCEPT"}
        c[(m, "n")] += 1
        if acc == {ref}:
            c[(m, "exact")] += 1
            continue
        c[(m, "failed")] += 1
        nq = [norm_q(p) for p in props]
        if not props:
            c[(m, "no query")] += 1
            continue
        if ref not in nq:
            c[(m, "wrong query")] += 1
            continue
        q = query_from(props[nq.index(ref)])
        st, info = concept_step(it["request"], q["metric"], d)
        kind = info["matched"] if st != "PASS" else "other validator step"
        c[(m, kind)] += 1
        hit = kind == "parent" and it["reference"][0][1] in info["options"]
        c[(m, "parent, options contain the reference metric")] += hit
        cases.append({"model": m, "nl_id": it["nl_id"], "language": it["language"], "metric": it["reference"][0][1], "matched": kind,
                      "options": info.get("options") if info else None, "option_hit": hit, "request": it["request"]})
    tot = Counter()
    for (m, k), v in c.items():
        tot[k] += v
    rows = ["| model | requests | exact | failed | wrong query | no query | vocabulary: parent only (clarification) | of these, options contain the reference metric | vocabulary: no term (outside the dictionary) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for m in MODELS:
        rows.append(f"| {SHORT[m]} | {c[(m, 'n')]} | {c[(m, 'exact')]} | {c[(m, 'failed')]} | {c[(m, 'wrong query')]} | {c[(m, 'no query')]} | "
                    f"{c[(m, 'parent')]} | {c[(m, 'parent, options contain the reference metric')]} | {c[(m, 'none')]} |")
    rows.append(f"| all | {tot['n']} | {tot['exact']} | {tot['failed']} | {tot['wrong query']} | {tot['no query']} | {tot['parent']} | "
                f"{tot['parent, options contain the reference metric']} | {tot['none']} |")
    by = Counter((x["metric"], x["language"], x["matched"]) for x in cases)
    voc = tot["parent"] + tot["none"]
    review = {"vocabulary": 52, "parent": 44, "none": 8, "option_hit_per_model": 16}
    same = (voc, tot["parent"], tot["none"]) == (review["vocabulary"], review["parent"], review["none"])
    per_model_hit = [c[(m, "parent, options contain the reference metric")] for m in MODELS]
    L = ["# DICT_BREAKDOWN_130 — V1 vocabulary failures on PARA-129 by concept match (T222, POST HOC)", "",
         f"Generated {utc()} by `stage130/dict_breakdown130.py` from R129 `main_dict/outcomes.jsonl` (P-a proposals) with the frozen "
         "`stage129/concept_validator.concept_step` and `DICT_129`. No new model call. `DICT_DECISION_129.md` is unchanged.", "",
         *rows, "",
         "By reference metric, language and match (pooled): " + ", ".join(f"{mt}/{lg}/{mm}: {v}" for (mt, lg, mm), v in sorted(by.items(), key=lambda x: -x[1])) + ".", "",
         f"**Comparison with the Stage 129 review (44 parent-only, 8 no term, 16/16 options per model):** "
         f"{'same' if same else 'DIFFERENT'} — file values: {voc} vocabulary failures, {tot['parent']} parent-only, {tot['none']} no term; "
         f"parent-only cases whose options contained the reference metric per model: {', '.join(map(str, per_model_hit))} "
         f"(of {', '.join(str(c[(m, 'parent')]) for m in MODELS)}). "
         + ("The review's '16/16 per model' counted every UNRESOLVED proposal (`DICT_129.json` → `unresolved`), which also includes wrong-metric "
            "proposals; restricted to correct queries, the counts are those in the table." if per_model_hit != [16, 16, 16] else ""), "",
         "Reading: most remaining V1 failures were not unknown words. The request matched only a broader concept, so the validator asked "
         "the user to choose, and the correct metric was among the options. Only the 'no term' cases used words outside the dictionary."]
    (TASK / "analysis/DICT_BREAKDOWN_130.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/DICT_BREAKDOWN_130.json", {"created_at_utc": utc(), "status": "POST HOC",
                                                         "per_model": {m: {k: c[(m, k)] for mm, k in c if mm == m} for m in MODELS},
                                                         "total": dict(tot), "same_as_review": same, "cases": cases})
    print("\n".join(rows))
    print("same as review:", same, per_model_hit)


if __name__ == "__main__":
    main()
