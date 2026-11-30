"""T166: AI cross-labelling agreement (Fleiss' kappa for k tools, pairwise Cohen's kappa) and the preregistered consensus rule.

Inputs: frontend/LOCAL_LABELS_126.csv (local tool) and frontend/EXTERNAL_LABELS_<tool>.csv (filled external sheets;\n`merge <tool>` builds that file from the returned parts in frontend/external_returned/<tool>/).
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


def gwet_ac1(rows):
    """Gwet's AC1 for k raters (robust to extreme prevalence, where kappa collapses)."""
    n, k, q = len(rows), len(rows[0]), len(LABELS)
    pa = sum(sum(c * (c - 1) for c in Counter(r).values()) / (k * (k - 1)) for r in rows) / n
    pi = {l: sum(r.count(l) for r in rows) / (n * k) for l in LABELS}
    pe = sum(p * (1 - p) for p in pi.values()) / (q - 1)
    return (pa - pe) / (1 - pe)


def regular_strata_agreement(tools, names, common):
    """Agreement on the regular strata (regular, neighbour_name), where almost every label is PRESERVES."""
    strata = {}
    for line in open(TASK / "frontend/NL_SET_126.jsonl", encoding="utf-8"):
        r = json.loads(line)
        strata[r["nl_id"]] = r["stratum"]
    reg = [i for i in common if strata.get(i) in ("regular", "neighbour_name")]
    rows = [[tools[n][i] for n in names] for i in reg]
    flagged = {n: {i for i in reg if tools[n][i] != "PRESERVES"} for n in names}
    return {"items": len(reg), "all_agree": sum(len(set(r)) == 1 for r in rows),
            "fleiss_kappa": round(fleiss(rows), 4), "gwet_ac1": round(gwet_ac1(rows), 4),
            "non_preserves_by_tool": {n: dict(Counter(tools[n][i] for i in flagged[n])) for n in names},
            "flag_overlap_pairwise": {f"{a}|{b}": len(flagged[a] & flagged[b]) for a, b in itertools.combinations(names, 2)},
            "flagged_by_all": len(set.intersection(*flagged.values()))}


def consensus_two(labels):
    """Sensitivity rule for two tools: agreement keeps the shared label's stratum; any AMBIGUOUS or disagreement -> 'ambiguous'."""
    a, b = labels
    if a != b or a == "AMBIGUOUS":
        return "ambiguous"
    return {"PRESERVES": "keep", "DIFFERENT": "exclude", "UNANSWERABLE": "unanswerable"}[a]


def populations(tools, names, rule):
    """Test-split P1/P2 sizes per ecosystem under a consensus rule (P1: ALLOW with nonempty gold; P2: DENY or APPROVAL)."""
    from .conditions_nl import score_nl
    bases = {json.loads(l)["base_id"]: json.loads(l) for l in open(TASK / "frontend/BASE_QUERIES_126.jsonl", encoding="utf-8")}
    empty = {"kind": "lines", "shown": [], "state": "CLARIFICATION"}
    out = Counter()
    for line in open(TASK / "frontend/NL_SET_126.jsonl", encoding="utf-8"):
        item = json.loads(line)
        if item["split"] != "test" or item["stratum"] not in ("regular", "neighbour_name"):
            continue
        s = score_nl(item, bases[item["base_id"]], empty)
        pop = "P1" if s["decision"] == "ALLOW" and s["gold_n"] > 0 else ("P2" if s["decision"] != "ALLOW" else None)
        if pop and rule([tools[n][item["nl_id"]] for n in names]) == "keep":
            out[f"{pop}_{s['ecosystem']}"] += 1
    return dict(sorted(out.items()))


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
        out["regular_strata"] = regular_strata_agreement(tools, names, common)
        out["populations_preregistered"] = populations(tools, names, consensus)
        # Superseded passes (e.g. the Antigravity run that could read the workspace, AM126-5): agreement with the current tools
        # and the populations if that pass replaced the current pass of the same provider.
        for path in sorted(glob.glob(str(TASK / "frontend/superseded/EXTERNAL_LABELS_*_attempt*.csv"))):
            name = path.rsplit("EXTERNAL_LABELS_", 1)[1][:-4]
            old = {r["nl_id"]: (r.get("label") or "").strip().upper() for r in csv.DictReader(open(path, encoding="utf-8-sig"))}
            ids = [i for i in common if old.get(i) in LABELS]
            entry = {"items": len(ids), "label_distribution": dict(Counter(old[i] for i in ids)),
                     "cohen_with_current": {n: round(cohen([old[i] for i in ids], [tools[n][i] for i in ids]), 4) for n in names}}
            if "gemini" in names and len(ids) == len(common):
                swapped = {**tools, "gemini": old}
                entry["populations_if_used_instead_of_gemini"] = populations(swapped, names, consensus)
                entry["consensus_if_used_instead_of_gemini"] = dict(Counter(consensus([swapped[n][i] for n in names]) for i in common))
            out.setdefault("superseded_passes", {})[name] = entry
        if "gemini" in names:
            rest = [n for n in names if n != "gemini"]
            out["sensitivity_without_gemini"] = {"tools": rest, "rule": "two tools: agree -> stratum of the shared label; else ambiguous",
                                                 "consensus": dict(Counter(consensus_two([tools[n][i] for n in rest]) for i in common)),
                                                 "populations": populations(tools, rest, consensus_two)}
    else:
        out["status"] = "WAITING_FOR_EXTERNAL_LABELS (D126-2)"
    write_json(TASK / "frontend/LABEL_AGREEMENT_126.json", out)
    print(json.dumps(out, indent=1))


def merge_returned(tool):
    """Combine the CSV parts returned by one external tool (frontend/external_returned/<tool>/*.csv) into
    frontend/EXTERNAL_LABELS_<tool>.csv after checking them against EXTERNAL_LABEL_SHEET_126.csv."""
    sheet = {r["nl_id"]: r for r in csv.DictReader(open(TASK / "frontend/EXTERNAL_LABEL_SHEET_126.csv", encoding="utf-8-sig"))}
    folder = TASK / "frontend/external_returned" / tool
    rows, problems = {}, Counter()
    for path in sorted(folder.glob("*.csv")):
        for r in csv.DictReader(open(path, encoding="utf-8-sig")):
            nl_id = (r.get("nl_id") or "").strip()
            label = (r.get("label") or "").strip().upper()
            if nl_id not in sheet:
                problems["unknown_nl_id"] += 1
            elif nl_id in rows:
                problems["duplicate_nl_id"] += 1
            elif (r.get("question") or "").strip() != sheet[nl_id]["question"].strip() or \
                    (r.get("candidate_typed_query") or "").strip() != sheet[nl_id]["candidate_typed_query"].strip():
                problems["changed_question_or_query"] += 1
            elif label not in LABELS:
                problems["invalid_or_empty_label"] += 1
            else:
                rows[nl_id] = {"nl_id": nl_id, "label": label, "alternative": (r.get("alternative") or "").strip()}
    missing = [i for i in sheet if i not in rows]
    out = TASK / f"frontend/EXTERNAL_LABELS_{tool}.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["nl_id", "label", "alternative"])
        w.writeheader()
        w.writerows(rows[i] for i in sheet if i in rows)
    report = {"created_at_utc": utc(), "tool": tool, "parts": len(list(folder.glob("*.csv"))), "valid_rows": len(rows),
              "sheet_rows": len(sheet), "missing": len(missing), "missing_first": missing[:20], "problems": dict(problems)}
    write_json(TASK / f"frontend/EXTERNAL_LABELS_{tool}_MERGE.json", report)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "merge":
        merge_returned(sys.argv[2])
    else:
        main()
