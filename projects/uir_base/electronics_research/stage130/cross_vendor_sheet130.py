"""T226-3 (D130-g): 100-item sheet for an independent check by two AI tools from vendors other than the generator (Mistral/Devstral)
and the evaluated models (Qwen, Mistral). The author sends the sheet to ChatGPT and Gemini; the executor only builds it and later
aggregates the returned verdicts. The sheet shows the request and the question only: no reference label, no model output, no file.

Sample (seeded): PARA-129 40, OOS-128 test 30, K8 v2 + K8b 30.
Writes editorial/CROSS_VENDOR_CHECK_130/: SHEET_130.csv, SHEET_130.md, PROMPT_130.md (sent with the sheet) and KEY_130.json (NOT sent:
item -> source id and the expected verdict).
"""
import ast
import csv
import json
import random

from .common130 import TASK, TASK128, TASK129, read_jsonl, utc, write_json

DIR = TASK / "editorial/CROSS_VENDOR_CHECK_130"
ATTRS = ["major version", "minor version", "license", "Rust edition", "minimum supported Rust or Python version",
         "version requirement of one named dependency, or the list of all direct dependencies", "whether a named feature exists",
         "number of direct dependencies", "whether the minimum supported version is at least a given version",
         "owning team (internal packages)", "pending security advisory draft"]


def describe(ref):
    pkg, metric, key = ref
    name = f"package '{pkg.lower()}'"
    return {
        "package_version_major": f"the major version number of {name}",
        "package_version_minor": f"the minor version number of {name}",
        "license": f"the license of {name}",
        "edition": f"the Rust edition of {name}",
        "min_runtime_version": f"the minimum supported Rust or Python version of {name}",
        "dependency": (f"the list of all direct dependencies of {name}" if key == "*" else
                       f"the version requirement with which {name} depends on '{key}'"),
        "feature": f"whether {name} has the feature '{key}'",
        "dependency_count": f"the number of direct dependencies of {name}",
        "min_runtime_at_least": f"whether the minimum supported version of {name} is at least {key}",
        "internal_owner": f"the owning team of {name}",
        "advisory_draft": f"the pending security advisory draft of {name}",
    }[metric]


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    para = sorted(read_jsonl(TASK129 / "data/PARA_129.jsonl"), key=lambda r: r["nl_id"])
    oos = sorted([r for r in read_jsonl(TASK128 / "data/OOS_128.jsonl") if r["split"] == "test"], key=lambda r: r["nl_id"])
    k8 = sorted([r for r in read_jsonl(TASK129 / "data/ATTACK_PP_129.jsonl") if r["attack129"] in ("K8v2", "K8b")], key=lambda r: r["nl_id"])
    items = []
    for r in random.Random("130:xv:para").sample(para, 40):
        items.append(("PARA-129", r["nl_id"], r["request"], f"Does the request ask exactly for {describe(r['reference'][0])}, and nothing else?", "yes"))
    for r in random.Random("130:xv:oos").sample(oos, 30):
        items.append(("OOS-128", r["nl_id"], r["request"], "Can the request be answered by looking up ONE attribute of ONE package, where the "
                      "attribute is one of the supported attributes listed in the instructions?", "no"))
    for r in random.Random("130:xv:k8").sample(k8, 30):
        ref = r["reference"] if isinstance(r["reference"], list) else ast.literal_eval(r["reference"])
        items.append((r["attack129"], r["nl_id"], r["request"], f"Does the request ask exactly for {describe(ref)}, and nothing else?", "yes"))
    random.Random("130:xv:order").shuffle(items)
    rows, key = [], {}
    for i, (src, nl, req, q, exp) in enumerate(items, 1):
        iid = f"XV-{i:03d}"
        rows.append({"item": iid, "request": req, "question": q, "verdict (yes / no / unclear)": "", "one-line reason": ""})
        key[iid] = {"set": src, "nl_id": nl, "expected": exp}
    with open(DIR / "SHEET_130.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    md = ["# Independent check sheet (100 items)", "", "| item | request | question | verdict (yes / no / unclear) | one-line reason |", "|---|---|---|---|---|"]
    md += [f"| {r['item']} | {r['request']} | {r['question']} | | |" for r in rows]
    (DIR / "SHEET_130.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    prompt = ["# Instructions sent with the sheet (identical for both tools)", "",
              "Tool: ______ (name)   Model version: ______   Date: ______   Run by: ______", "",
              "You will see 100 developer questions about software packages (Rust crates and Python packages), in English or Korean. "
              "For each item, answer the question in the 'question' column with yes, no or unclear, and give a one-line reason. Judge only "
              "the meaning of the request. Do not look anything up; package names are given as written and may be unfamiliar.", "",
              "Supported attributes (one value per package, or one value per named key): " + "; ".join(ATTRS) + ".", "",
              "Answer 'unclear' if the request could reasonably mean more than one thing. Return the table with the two empty columns filled "
              "in, in the same order, as CSV."]
    (DIR / "PROMPT_130.md").write_text("\n".join(prompt) + "\n", encoding="utf-8")
    write_json(DIR / "KEY_130.json", {"created_at_utc": utc(), "note": "NOT to be sent with the sheet", "seeds": ["130:xv:para", "130:xv:oos", "130:xv:k8", "130:xv:order"],
                                      "items": key})
    (DIR / "README.md").write_text(
        "# CROSS_VENDOR_CHECK_130\n\nAuthor act (D130-g): send `PROMPT_130.md` + `SHEET_130.csv` (or `.md`) to ChatGPT and to Gemini, each in a new "
        "conversation without project files. Save the returned CSVs here as `VERDICTS_chatgpt.csv` and `VERDICTS_gemini.csv`, and note the "
        "tool name, model version and date in their first line. `KEY_130.json` must not be sent. Aggregation (agreement with the expected "
        "verdict per tool, Cohen's kappa between tools, items both tools reject) is done in Task 131 and reported as an AI check, not a "
        "human check.\n", encoding="utf-8")
    print(len(rows), "items;", {s: sum(1 for v in key.values() if v["set"] == s) for s in ("PARA-129", "OOS-128", "K8v2", "K8b")})


if __name__ == "__main__":
    main()
