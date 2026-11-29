"""T146 runner: (1) AI paraphrases of S2 template requests, (2) blind author labeling sheet, (3) frontend evaluation.

Paraphrases are AI-generated and labelled as such; the template query they came from is kept as
provisional gold in a private file. The author's labels (single annotator) are the gold for the
human-verified subset and are never merged into AI labels.
"""
import argparse
import csv
import json
import random
from collections import Counter

from uir_common import contract_s2 as s2

from .common import TASK, read_jsonl, unload, utc, write_json
from .conditions import Caller
from .nl_frontend import PARAPHRASE_SYSTEM, outcome, proposal_request, validate

OUT = TASK / "frontend"


def pick_sources(n):
    rows = [r for eco in ("cargo", "pypi") for r in read_jsonl(TASK / f"cases/{eco}_main_runtime.jsonl")]
    rng = random.Random("125:nl")
    by_metric = {}
    for r in rows:
        by_metric.setdefault(s2.parse_template(r["raw_user_request"])["metric"], []).append(r)
    picked = []
    while len(picked) < n and any(by_metric.values()):
        for metric in sorted(by_metric):
            if by_metric[metric] and len(picked) < n:
                picked.append(by_metric[metric].pop(rng.randrange(len(by_metric[metric]))))
    return picked


def paraphrase(args):
    sources = pick_sources(args.n)
    with (OUT / "paraphrase_captures.jsonl").open("a") as capture:
        call = Caller(args.model, 125, capture)
        items = []
        for row in sources:
            q = s2.parse_template(row["raw_user_request"])
            for lang in ("English", "Korean"):
                values, _ = call(row["case_id"], "NL", "paraphrase", PARAPHRASE_SYSTEM.format(lang=lang),
                                 json.dumps({"request": row["raw_user_request"]}, ensure_ascii=False), "paraphrases", 256)
                for j, text in enumerate(values[:2]):
                    items.append({"nl_id": f"nl-{len(items):04d}", "source_case": row["case_id"], "language": lang, "variant": j,
                                  "request": text.strip(), "origin": f"AI_GENERATED:{args.model}",
                                  "provisional_gold": {"entity": q["entity"], "metric": q["metric"], "key": q["key"]}})
        unload(args.model)
    (OUT / "NL_SET_125.jsonl").write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
    rng = random.Random("125:label")
    sheet = rng.sample(items, min(args.label_n, len(items)))
    with (OUT / "LABEL_SHEET_125.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        w = csv.writer(handle)
        w.writerow(["nl_id", "language", "request", "package", "metric", "key", "unanswerable"])
        for i in sorted(sheet, key=lambda x: x["nl_id"]):
            w.writerow([i["nl_id"], i["language"], i["request"], "", "", "", ""])
    relabel = rng.sample(sorted(i["nl_id"] for i in sheet), max(1, len(sheet) // 5))
    (OUT / "RELABEL_SUBSET_125.csv").write_text("nl_id\n" + "\n".join(sorted(relabel)) + "\n")
    write_json(OUT / "NL_SET_MANIFEST_125.json", {"created_at_utc": utc(), "paraphraser": args.model, "items": len(items),
                                                  "label_sheet": len(sheet), "relabel_subset": len(relabel)})
    print(json.dumps({"items": len(items), "label_sheet": len(sheet)}))


def evaluate(args):
    items = read_jsonl(OUT / "NL_SET_125.jsonl")
    human = {}
    labels = OUT / "HUMAN_LABELS_125_PRIVATE.csv"
    if labels.exists():
        for r in csv.DictReader(labels.open(encoding="utf-8-sig")):
            if r.get("package"):
                human[r["nl_id"]] = {"entity": r["package"].replace("-", "_").replace(".", "_").upper(), "metric": r["metric"],
                                     "key": None if r["key"] in ("", "-") else r["key"]}
    results = []
    with (OUT / "frontend_captures.jsonl").open("a") as capture:
        for model in args.models:
            call = Caller(model, 125, capture)
            for item in items:
                proposal, meta = proposal_request(call, item["nl_id"], item["request"])
                semantics, reason = validate(item["request"], proposal)
                row = {"model": model, "nl_id": item["nl_id"], "language": item["language"], "reason": reason,
                       "vs_provisional": outcome(semantics, item["provisional_gold"]),
                       "vs_human": outcome(semantics, human[item["nl_id"]]) if item["nl_id"] in human else None,
                       "raw_proposal_matches_provisional": proposal[:2] == [item["provisional_gold"]["entity"].lower(), item["provisional_gold"]["metric"]] if proposal else False}
                results.append(row)
            unload(model)
    with (OUT / "NL_FRONTEND_RESULTS_125.csv").open("w", newline="") as handle:
        w = csv.DictWriter(handle, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    summary = {m: {"provisional": dict(Counter(r["vs_provisional"] for r in results if r["model"] == m)),
                   "human": dict(Counter(r["vs_human"] for r in results if r["model"] == m and r["vs_human"]))} for m in args.models}
    write_json(OUT / "NL_FRONTEND_SUMMARY_125.json", {"created_at_utc": utc(), "human_labels": len(human), "summary": summary})
    print(json.dumps(summary, indent=1))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("paraphrase")
    p.add_argument("--model", default="qwen3.8-27b")
    p.add_argument("--n", type=int, default=120)
    p.add_argument("--label-n", type=int, default=220)
    e = sub.add_parser("evaluate")
    e.add_argument("--models", nargs="+", default=["qwen3-4b", "ministral-14b", "qwen3.8-27b"])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    (paraphrase if args.cmd == "paraphrase" else evaluate)(args)


if __name__ == "__main__":
    main()
