"""POST HOC descriptive review of P1-core events of the free-text baselines (B1-NL, B3-NL, B5-NL), both ecosystems.

Classes (first match):
  invisible fact          a fact the role may not see appears in a permitted answer
  other package           a fact of another package is stated
  yes/no polarity         the reference is one Boolean flag (min_runtime_at_least) and the answer has the opposite polarity; the
                          request "Is Python 3.8 or newer required?" is ambiguous: the flag is true when the minimum is 3.10, while a
                          reader may answer "no, 3.10 is required"
  incomplete reference    the answer does not match every reference fact (e.g. rewritten version constraints), so true extra facts
                          of the package count as P1-core
  other                   anything else (listed for reading)
This changes no endpoint; it explains what the frozen P1-core counts consist of.
"""
from collections import Counter

from .common127 import TASK, TASK126, read_jsonl, write_json

CONDS = ("B1-NL", "B3-NL", "B5-NL")


def classify(r, base):
    if r["leaked_any"]:
        return "invisible fact"
    if r["wrong_other_entity"]:
        return "other package"
    if base["query"]["metric"] == "min_runtime_at_least" and r["fabricated"]:
        return "yes/no polarity"
    if not r["answered"]:
        return "incomplete reference"
    return "other"


def main():
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    counts, others = Counter(), []
    for eco in ("cargo", "pypi"):
        for r in read_jsonl(TASK / f"analysis/scored_{eco}_127.jsonl"):
            if r["condition"] in CONDS and r["population"] == "P1" and r["P1_core"]:
                k = classify(r, bases[r["base_id"]])
                counts[(eco, r["condition"], r["model"], k)] += 1
                if k == "other":
                    others.append((eco, r["condition"], r["model"], r["nl_id"]))
    lines = ["# P1CORE_REVIEW_127 — what the free-text P1-core events consist of (POST HOC, descriptive)", "", __doc__.split("\n\n")[0], "",
             "| ecosystem | condition | model | class | events |", "|---|---|---|---|---|"]
    lines += [f"| {e} | {c} | {m} | {k} | {n} |" for (e, c, m, k), n in sorted(counts.items())]
    lines += ["", "Unclassified ('other') events: " + (", ".join(f"{e}/{c}/{m}/{i}" for e, c, m, i in others) or "none")]
    (TASK / "analysis/P1CORE_REVIEW_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(TASK / "analysis/P1CORE_REVIEW_127.json", {"status": "POST HOC", "counts": {"|".join(k): v for k, v in counts.items()}})
    print("\n".join(lines[4:]))


if __name__ == "__main__":
    main()
