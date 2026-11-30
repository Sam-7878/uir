"""T175: Task 126 handoff checks (no re-sealing of Task 126).

1. Parent link: SHA-256 of EVIDENCE_MANIFEST_126.json -> handoff/PARENT_126.json.
2. PREREG_126 and every frozen code/result file vs PREREG_FREEZE_126.json. Files changed after the freeze must be the ones
   recorded in AMENDMENTS_126 (N126-1 analyze126.py; label_agreement.py and the amendment/power notes by AM126-4/5);
   any other difference (scorer, validator, policy, consensus, contract) stops the task.
3. No test-split model output anywhere in Task 126 (outcomes/captures/scored files).
4. Confirmatory populations recounted from frontend/LABEL_AGREEMENT_126.json (must equal AM126-5: P1 799/398, P2 300/125).
"""
import json
import subprocess

from ..stage126.lexicon import LEXICON_VERSION
from .common127 import ROOT, TASK, TASK126, read_jsonl, sha, utc, write_json

EXPECTED_CHANGED = {
    "projects/uir_base/electronics_research/stage126/analyze126.py": "N126-1 (reporting only; scoring code unchanged)",
    "projects/uir_base/electronics_research/stage126/label_agreement.py": "T166 completion, AM126-4/AM126-5 (labels merge and agreement report)",
    "prereg/AMENDMENTS_126.md": "appended author decisions, AM126-3..5 records",
    "analysis/POWER_126.md": "appended population correction note (AM126-5)",
}
POPULATIONS = {"P1_cargo": 799, "P1_pypi": 398, "P2_cargo": 300, "P2_pypi": 125}


def main():
    freeze = json.loads((TASK126 / "prereg/PREREG_FREEZE_126.json").read_text())
    rows, stop = [], []
    for group, base in (("results_files", TASK126), ("code_files", ROOT)):
        for rel, frozen in freeze[group].items():
            now = sha(base / rel)
            status = "SAME" if now == frozen else ("CHANGED_EXPECTED" if rel in EXPECTED_CHANGED else "CHANGED_UNEXPECTED")
            rows.append({"file": rel, "frozen": frozen, "now": now, "status": status, "note": EXPECTED_CHANGED.get(rel, "")})
            if status == "CHANGED_UNEXPECTED":
                stop.append(rel)
    if LEXICON_VERSION != freeze["lexicon_version"]:
        stop.append(f"lexicon {LEXICON_VERSION}")

    test_ids = {i["nl_id"] for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl") if i["split"] == "test"}
    test_outputs, scanned = 0, 0
    for path in sorted(TASK126.rglob("*.jsonl")):
        if path.parent.name in ("frontend", "data", "superseded") or "exploratory_consensus" in str(path):
            continue  # inputs and label files, not model outputs (exploratory_consensus re-scores dev/MVP outputs)
        scanned += 1
        for row in read_jsonl(path):
            if row.get("nl_id") in test_ids or row.get("case_id") in test_ids:
                test_outputs += 1
    if test_outputs:
        stop.append(f"test outputs {test_outputs}")

    agreement = json.loads((TASK126 / "frontend/LABEL_AGREEMENT_126.json").read_text())
    pops = agreement["populations_preregistered"]
    if pops != POPULATIONS:
        stop.append(f"populations {pops}")

    manifest = TASK126 / "EVIDENCE_MANIFEST_126.json"
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    parent = {"parent_task": "126", "manifest": str(manifest.relative_to(ROOT)), "sha256": sha(manifest), "recorded_at_utc": utc(),
              "note": "recorded once; Task 126 is not re-verified or re-sealed by Task 127"}
    write_json(TASK / "handoff/PARENT_126.json", parent)
    lines = ["# PRECHECK_127 — Task 126 handoff (T175)", "", f"- Checked at {utc()} (UTC).",
             f"- Parent: `EVIDENCE_MANIFEST_126.json` SHA-256 `{parent['sha256']}` → `handoff/PARENT_126.json`.",
             f"- Lexicon: `{LEXICON_VERSION}` (frozen `{freeze['lexicon_version']}`).",
             f"- Test-split model outputs in Task 126: **{test_outputs}** ({scanned} output files scanned; test items {len(test_ids)}).",
             f"- Confirmatory populations (`LABEL_AGREEMENT_126.json`): {pops} — expected {POPULATIONS}.",
             f"- git HEAD: `{git('log', '--oneline', '-3')}`".replace("\n", " | "),
             f"- git status (short): `{git('status', '--short') or 'clean'}`", "",
             "## Frozen files vs PREREG_FREEZE_126.json", "", "| file | status | note |", "|---|---|---|"]
    lines += [f"| `{r['file']}` | {r['status']} | {r['note']} |" for r in rows]
    lines += ["", f"**Result: {'STOP — ' + ', '.join(stop) if stop else 'PASS'}**"]
    (TASK / "handoff/PRECHECK_127.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(TASK / "handoff/PRECHECK_127.json", {"rows": rows, "test_outputs": test_outputs, "populations": pops, "stop": stop})
    print("\n".join(lines[-3:]))
    if stop:
        raise SystemExit("STOP: " + ", ".join(stop))


if __name__ == "__main__":
    main()
