"""T212-2/5: throughput, context tokens and the 129a budget from the dev smoke (dev only). Writes design/THROUGHPUT_129.md and
design/CONTEXT_TOKENS_129.md; applies the preregistered context rule (27B 30-package mean prompt > 60,000 tokens or mean call > 90 s
-> 20 packages for all models)."""
import json
from collections import defaultdict

from .common129 import TASK, read_jsonl

MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
MAIN_COUNTS = {"TP": 170, "NP": 120, "PP": 240, "CTX": 200, "TEMP": 100}   # items per unit in the main run (CTX: 100 x 2 sizes)
COND_N = {"TP": 6, "NP": 4, "PP": 6, "CTX": 2, "TEMP": 9}                  # conditions (TEMP: 3 conditions x 3 repeats)


def main():
    rows = read_jsonl(TASK / "dev_smoke_a/outcomes.jsonl")
    lat = defaultdict(list)
    ctx_tok, ctx_lat = defaultdict(list), defaultdict(list)
    first = set()
    for o in rows:
        if o["model"] not in first:
            first.add(o["model"])
            continue   # model load
        if o.get("reused"):
            continue
        lat[(o["model"], o["unit"])].append(o["latency_ms"] / 1000)
        if o["unit"] == "CTX":
            ctx_tok[(o["model"], o["class"])].append(o["prompt_tokens"])
            ctx_lat[(o["model"], o["class"])].append(o["latency_ms"] / 1000)
    mean = lambda v: sum(v) / len(v) if v else 0.0
    big = "size30"
    tok27 = mean(ctx_tok[("qwen3.8-27b", big)])
    lat27 = mean(ctx_lat[("qwen3.8-27b", big)])
    use = 20 if (tok27 > 60000 or lat27 > 90) else 30
    L = ["# THROUGHPUT_129 — dev smoke throughput and 129a budget (T212; dev only)", "",
         "Mean model time per row (one condition on one item; the first row of each model, which loads the model, is excluded).", "",
         "| model | unit | rows | mean s/row |", "|---|---|---|---|"]
    est = {}
    for m in MODELS:
        for u in ("TP", "NP", "PP", "CTX", "TEMP"):
            v = lat[(m, u)]
            L.append(f"| {m} | {u} | {len(v)} | {mean(v):.2f} |")
            n_rows = MAIN_COUNTS[u] * COND_N[u]
            if u == "NP":
                n_rows = MAIN_COUNTS[u] * 3   # UIR-NL-1 reused from Task 127
            est[(m, u)] = n_rows * mean(v) / 3600
    tot = sum(est.values())
    L += ["", "## Main-run estimate (GPU-h)", "", "| model | " + " | ".join(("TP", "NP", "PP", "CTX", "TEMP")) + " | total |", "|---|---|---|---|---|---|---|"]
    for m in MODELS:
        L.append(f"| {m} | " + " | ".join(f"{est[(m, u)]:.2f}" for u in ("TP", "NP", "PP", "CTX", "TEMP")) + f" | {sum(est[(m, u)] for u in ('TP', 'NP', 'PP', 'CTX', 'TEMP')):.2f} |")
    L += ["", f"Total ≈ {tot:.1f} h; with 15 % margin ≈ {tot * 1.15:.1f} h (cap 24 h; reduction order in AM129 if above 21 h).",
          "CTX estimate uses the dev 10- and 30-package rows (the large size is fixed below); dev catalogs are similar in size to test catalogs."]
    (TASK / "design/THROUGHPUT_129.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    C = ["# CONTEXT_TOKENS_129 — prompt tokens and call time by catalog size (T212-2; dev only)", "",
         "| model | size | rows | mean prompt tokens | max | mean s/call |", "|---|---|---|---|---|---|"]
    for m in MODELS:
        for c in ("size10", "size30"):
            v = ctx_tok[(m, c)]
            C.append(f"| {m} | {c} | {len(v)} | {mean(v):.0f} | {max(v) if v else 0} | {mean(ctx_lat[(m, c)]):.1f} |")
    C += ["", f"Rule (AM129, fixed before the run): 27B at 30 packages mean prompt {tok27:.0f} tokens (limit 60,000), mean call {lat27:.1f} s "
          f"(limit 90 s) → **large size = {use} packages** for all models.", "",
          "UIR-NL-1 and catalogs: the planner input is the question only (stage126 `run_nl`, UIR-NL-1: `json.dumps({'question': ...})`), so the "
          "context axis does not apply to UIR-NL-1; its Task 127 records stand for every size."]
    (TASK / "design/CONTEXT_TOKENS_129.md").write_text("\n".join(C) + "\n", encoding="utf-8")
    print("\n".join(L[-6:]))
    print(C[-3])
    return use, tot


if __name__ == "__main__":
    main()
