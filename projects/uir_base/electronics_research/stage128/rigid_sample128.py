"""T204-3 (128b): samples for the structure-burden and rigidity experiment.

Test (seed '128:rigid'): Cargo regular P1 200 (stratified by language x metric, proportional, largest remainder; yes/no threshold items
and the CASSOWARY dependency[rustversion] reference defect excluded, Task 127 label consensus keep; sample128.eligible) + all Cargo
test hard-stratum sentences (ambiguous_no_metric, multi_metric, unanswerable_field: 156) + OOS-128 (120) = 476 sentences.
Dev (seed '128:rigid-dev'): Cargo dev regular P1 40 (same rules) + dev hard 20 (proportional to stratum) + OOS-dev 12.
"""
import json
import random
from collections import Counter, defaultdict

from .common128 import TASK, TASK126, read_jsonl
from .sample128 import eligible, stratified

HARD = ("ambiguous_no_metric", "multi_metric", "unanswerable_field")
MULTI_REF = {"en": ["license", "edition"], "ko": ["license", "dependency_count"]}   # the two stage126 multi_metric templates


def hard_items(split, n=None, seed=None):
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    pool = sorted((i for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")
                   if i["split"] == split and i["stratum"] in HARD and bases[i["base_id"]]["ecosystem"] == "cargo"), key=lambda i: i["nl_id"])
    if n is None:
        return pool
    rng = random.Random(seed)
    groups = defaultdict(list)
    for i in pool:
        groups[i["stratum"]].append(i)
    quota = {k: n * len(v) / len(pool) for k, v in groups.items()}
    alloc = {k: int(q) for k, q in quota.items()}
    for k in sorted(quota, key=lambda k: (-(quota[k] - alloc[k]), k))[: n - sum(alloc.values())]:
        alloc[k] += 1
    return sorted((x for k, v in sorted(groups.items()) for x in rng.sample(v, alloc[k])), key=lambda i: i["nl_id"])


def build(split):
    pool, _ = eligible(split)
    regular = [i for i in pool if i["population"] == "P1" and i["stratum"] == "regular"]
    if split == "test":
        reg = stratified(regular, 200, "128:rigid")
        hard = hard_items("test")
        oos_path = TASK / "data/OOS_128.jsonl"
    else:
        reg = stratified(regular, 40, "128:rigid-dev")
        hard = hard_items("dev", 20, "128:rigid-dev:hard")
        oos_path = TASK / "data/OOS_DEV_128.jsonl"
    oos = read_jsonl(oos_path) if oos_path.exists() else []
    rows = [dict(i, group="regular") for i in reg] + [dict(i, group="hard") for i in hard] + [dict(i, group="oos") for i in oos]
    return rows, len(oos)


def write(split):
    rows, n_oos = build(split)
    name = "RIGID_SAMPLE_128.jsonl" if split == "test" else "RIGID_DEV_128.jsonl"
    (TASK / "data" / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"file": name, "n": len(rows), "groups": dict(Counter(r["group"] for r in rows)),
            "hard_strata": dict(Counter(r["stratum"] for r in rows if r["group"] == "hard")), "oos": n_oos,
            "languages": dict(Counter(r["language"] for r in rows))}


if __name__ == "__main__":
    for s in ("dev", "test"):
        print(json.dumps(write(s), ensure_ascii=False))
