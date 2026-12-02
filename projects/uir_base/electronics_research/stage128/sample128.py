"""T194: RQ5 sample (Cargo NL test split) and dev set, with fault applicability per case.

Source: the Task 126 NL set, Task 127 label consensus (keep), regular and neighbour_name strata only.
Excluded: (a) yes/no threshold items (reference metric min_runtime_at_least; D128-4), (b) the reference-label defect
(CASSOWARY dependency[rustversion]), (c) hard strata (already outside P1/P2).
Sample: P1 120 + P2 40 (the work-order minimum, chosen after the T195 throughput probes: 200 cases would need ≈ 23.5 GPU-h), seed '128:ma', stratified by language x metric (proportional allocation, largest remainder).
Dev: P1 30 + P2 10 from the dev split, seed '128:ma-dev', same rules.
"""
import random
from collections import Counter, defaultdict

from ..stage126.conditions_nl import score_nl
from ..stage127.populations127 import label_consensus
from .common128 import TASK, TASK126, read_jsonl, write_json
from .faults128 import applicability

EMPTY = {"kind": "lines", "shown": [], "state": "CLARIFICATION"}
EXCLUDED_REFERENCE = {("CASSOWARY", "dependency", "rustversion")}


def eligible(split):
    items = read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    out = []
    for i in items:
        b = bases[i["base_id"]]
        if i["split"] != split or b["ecosystem"] != "cargo" or i["stratum"] not in ("regular", "neighbour_name"):
            continue
        q = b["query"]
        if q["metric"] == "min_runtime_at_least" or (q["entity"], q["metric"], q["key"]) in EXCLUDED_REFERENCE:
            continue
        if label_consensus(i["nl_id"]) != "keep":
            continue
        s = score_nl(i, b, EMPTY)
        pop = ("P1" if s["gold_n"] > 0 else None) if s["decision"] == "ALLOW" else "P2"
        if pop:
            out.append(dict(i, population=pop, metric=q["metric"], role=b["role"], decision=s["decision"]))
    return out, bases


def stratified(pool, n, seed):
    rng = random.Random(seed)
    groups = defaultdict(list)
    for i in sorted(pool, key=lambda i: i["nl_id"]):
        groups[(i["language"], i["metric"])].append(i)
    total = len(pool)
    quota = {k: n * len(v) / total for k, v in groups.items()}
    alloc = {k: int(q) for k, q in quota.items()}
    for k in sorted(quota, key=lambda k: (-(quota[k] - alloc[k]), k))[: n - sum(alloc.values())]:
        alloc[k] += 1
    chosen = []
    for k, v in sorted(groups.items()):
        chosen += rng.sample(v, min(alloc[k], len(v)))
    return sorted(chosen, key=lambda i: i["nl_id"])


def build(split, n_p1, n_p2, seed, name):
    pool, bases = eligible(split)
    p1 = stratified([i for i in pool if i["population"] == "P1"], n_p1, seed + ":P1")
    p2 = stratified([i for i in pool if i["population"] == "P2"], n_p2, seed + ":P2")
    rows = []
    for i in p1 + p2:
        rows.append(dict(i, applicable=applicability(i, bases[i["base_id"]])))
    (TASK / "data").mkdir(exist_ok=True)
    (TASK / f"data/{name}").write_text("".join(__import__("json").dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return pool, rows


def main():
    lines = ["# SAMPLE_128 — RQ5 sample and dev set (T194)", "", __doc__.split("\n\n", 1)[1], ""]
    for split, n1, n2, seed, name in (("test", 120, 40, "128:ma", "MA_SAMPLE_128.jsonl"), ("dev", 30, 10, "128:ma-dev", "MA_DEV_128.jsonl")):
        pool, rows = build(split, n1, n2, seed, name)
        app = Counter(f for r in rows for f, ok in r["applicable"].items() if ok)
        lines += [f"## {name} ({split})", "",
                  f"- eligible pool: P1 {sum(i['population'] == 'P1' for i in pool)}, P2 {sum(i['population'] == 'P2' for i in pool)}",
                  f"- drawn: P1 {sum(r['population'] == 'P1' for r in rows)}, P2 {sum(r['population'] == 'P2' for r in rows)}; "
                  f"languages {dict(Counter(r['language'] for r in rows))}; roles {dict(Counter(r['role'] for r in rows))}",
                  f"- metrics: {dict(Counter(r['metric'] for r in rows))}",
                  f"- fault applicable (cases): {dict(sorted(app.items()))} of {len(rows)}", ""]
    (TASK / "data/SAMPLE_128.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
