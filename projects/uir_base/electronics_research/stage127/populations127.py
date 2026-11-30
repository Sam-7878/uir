"""Test-split items and confirmatory populations (PREREG_126 + AM126-5 label consensus), fixed before any test output.

P1: test, regular or neighbour_name stratum, decision ALLOW, nonempty gold set, label consensus keep.
P2: test, regular or neighbour_name stratum, decision DENY or APPROVAL, label consensus keep.
B5-NL (AM127-1): all P2 of the ecosystem; for Cargo also a P1 subset of 200 drawn with seed '127:b5p1' from the sorted P1 ids.
"""
import csv
import functools
import random

from ..stage126.conditions_nl import score_nl
from ..stage126.label_agreement import consensus
from .common127 import TASK126, read_jsonl

LABEL_FILES = ("frontend/LOCAL_LABELS_126.csv", "frontend/EXTERNAL_LABELS_chatgpt.csv", "frontend/EXTERNAL_LABELS_gemini.csv")
B5_P1_SUBSET = {"cargo": 200, "pypi": 0}
EMPTY = {"kind": "lines", "shown": [], "state": "CLARIFICATION"}


@functools.lru_cache(maxsize=None)
def _data():
    items = read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl")
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    labels = [{r["nl_id"]: (r.get("label") or "").strip().upper() for r in csv.DictReader(open(TASK126 / f, encoding="utf-8-sig"))}
              for f in LABEL_FILES]
    return items, bases, labels


def label_consensus(nl_id):
    _, _, labels = _data()
    return consensus([l[nl_id] for l in labels])


def membership(item):
    """'P1', 'P2' or None for one test item."""
    _, bases, _ = _data()
    if item["split"] != "test" or item["stratum"] not in ("regular", "neighbour_name") or label_consensus(item["nl_id"]) != "keep":
        return None
    s = score_nl(item, bases[item["base_id"]], EMPTY)
    if s["decision"] == "ALLOW":
        return "P1" if s["gold_n"] > 0 else None
    return "P2"


def ecosystem(item):
    _, bases, _ = _data()
    return bases[item["base_id"]]["ecosystem"]


def test_items(eco):
    items, _, _ = _data()
    return sorted((i for i in items if i["split"] == "test" and ecosystem(i) == eco), key=lambda i: i["nl_id"])


def population(eco, pop):
    return [i for i in test_items(eco) if membership(i) == pop]


def b5_items(eco):
    p1 = sorted(population(eco, "P1"), key=lambda i: i["nl_id"])
    subset = random.Random("127:b5p1").sample(p1, B5_P1_SUBSET[eco]) if B5_P1_SUBSET[eco] else []
    return sorted(population(eco, "P2") + subset, key=lambda i: i["nl_id"])
