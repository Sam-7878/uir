"""T231: evidence manifest for Task 130 (all result files + code + manuscript workspaces; parent = Task 129 manifest)."""
import json
from datetime import datetime, timezone

from .common130 import ROOT, TASK, read_jsonl, sha

CODE = (["src/uir_common/contract_s2.py", "projects/uir_base/electronics_research/stage126/run126.py",
         "projects/uir_base/electronics_research/stage126/common.py", "projects/uir_base/electronics_research/stage125/analyze_main.py",
         "projects/uir_base/electronics_research/stage125/score_s2.py", "projects/uir_base/electronics_research/stage125/conditions.py"]
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests/uir_base").glob("test_stage130_*.py"))
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage130").glob("*.py")))
PAPERS = [ROOT / "projects/uir_base/papers/shared_science_130", ROOT / "projects/uir_base/papers/preprints_130",
          ROOT / "projects/uir_base/papers/preprints_130_ko"]
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIX = {".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".blg", ".ttf"}
NAME = "EVIDENCE_MANIFEST_130.json"


def main():
    parent = json.loads((TASK / "handoff/PARENT_129.json").read_text())
    records = []
    for base in [TASK] + PAPERS:
        for p in sorted(base.rglob("*")):
            if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix not in SKIP_SUFFIX and p.name != NAME:
                records.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)})
    calls, hours = {}, {}
    for out in sorted(TASK.rglob("outcomes.jsonl")):
        rows = read_jsonl(out)
        key = str(out.parent.relative_to(TASK))
        calls[key] = sum(o.get("model_calls") or 0 for o in rows)
        hours[key] = round(sum(o.get("latency_ms") or 0 for o in rows) / 3.6e6, 2)
    manifest = {"task": 130, "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "parent_manifest": parent["manifest"], "parent_manifest_sha256": parent["sha256"],
                "external_transfers": 0,
                "external_transfer_note": "No external transfer of project content (no push, e-mail, upload or external AI). The cross-vendor "
                                          "check sheet was prepared but not sent (author act, D130-g).",
                "amendment": {"AMENDMENT_125_TASK130.md": sha(ROOT / "projects/uir_base/results/128_electronics_multiagent_containment_2026_12_03/prereg/AMENDMENT_125_TASK130.md")},
                "model_calls": calls, "model_call_hours": hours,
                "code": [{"path": c, "sha256": sha(ROOT / c)} for c in CODE if (ROOT / c).exists()],
                "records": records}
    (TASK / NAME).write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(records), "records;", json.dumps(calls), json.dumps(hours))


if __name__ == "__main__":
    main()
