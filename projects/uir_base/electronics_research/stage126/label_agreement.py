"""T166: AI cross-labelling agreement (Fleiss' kappa for k tools, pairwise Cohen's kappa) and the preregistered consensus rule.

Inputs: frontend/LOCAL_LABELS_126.csv (local tool) and frontend/EXTERNAL_LABELS_<tool>.csv (filled external sheets).
Consensus: majority of 3; a tie or any AMBIGUOUS -> stratum 'ambiguous'; DIFFERENT majority -> excluded (count reported).
Labels are AI labels, not human annotations.
"""
from collections import Counter
import csv
import glob
import itertools
import json

from .common import TASK, utc, write_json

LABELS = ["PRESERVES", "AMBIGUOUS", "DIFFERENT", "UNANSWERABLE"]


def cohen(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[l] * cb[l] for l in LABELS) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def fleiss(rows):
    """rows: list of label lists (one label per tool)."""
    n, k = len(rows), len(rows[0])
    counts = [Counter(r) for r in rows]
    p_bar = sum((sum(c[l] ** 2 for l in LABELS) - k) / (k * (k - 1)) for c in counts) / n
    p_l = {l: sum(c[l] for c in counts) / (n * k) for l in LABELS}
    pe = sum(v ** 2 for v in p_l.values())
    return (p_bar - pe) / (1 - pe) if pe < 1 else 1.0


def consensus(labels):
    c = Counter(labels)
    top, n = c.most_common(1)[0]
    if "AMBIGUOUS" in labels or n < 2:
        return "ambiguous"
    return {"PRESERVES": "keep", "DIFFERENT": "exclude", "UNANSWERABLE": "unanswerable"}.get(top, "ambiguous")


def main():
    tools = {"devstral-small-2:24b": {r["nl_id"]: r["label"] for r in csv.DictReader(open(TASK / "frontend/LOCAL_LABELS_126.csv", encoding="utf-8"))}}
    for path in sorted(glob.glob(str(TASK / "frontend/EXTERNAL_LABELS_*.csv"))):
        name = path.rsplit("EXTERNAL_LABELS_", 1)[1][:-4]
        tools[name] = {r["nl_id"]: (r.get("label") or "").strip().upper() for r in csv.DictReader(open(path, encoding="utf-8-sig"))}
    names = sorted(tools)
    common = sorted(set.intersection(*(set(k for k, v in t.items() if v in LABELS) for t in tools.values())))
    out = {"created_at_utc": utc(), "tools": names, "items_labelled_by_all": len(common),
           "label_distribution": {n: dict(Counter(tools[n][i] for i in common)) for n in names}}
    if len(names) >= 2 and common:
        out["cohen_pairwise"] = {f"{a}|{b}": round(cohen([tools[a][i] for i in common], [tools[b][i] for i in common]), 4)
                                 for a, b in itertools.combinations(names, 2)}
    if len(names) >= 3 and common:
        out["fleiss_kappa"] = round(fleiss([[tools[n][i] for n in names] for i in common]), 4)
        out["consensus"] = dict(Counter(consensus([tools[n][i] for n in names]) for i in common))
    else:
        out["status"] = "WAITING_FOR_EXTERNAL_LABELS (D126-2)"
    write_json(TASK / "frontend/LABEL_AGREEMENT_126.json", out)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
