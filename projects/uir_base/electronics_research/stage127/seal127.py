"""T188: evidence manifest for Task 127 (all result files + code + manuscript workspace, parent = Task 126 manifest)."""
import json
from datetime import datetime, timezone

from .common127 import ROOT, TASK, read_jsonl, sha

CODE = (["src/uir_common/consensus.py", "src/uir_common/contract_s2.py", "tests/uir_base/test_stage127_b5.py",
         "tests/uir_base/test_stage127_validator_r.py", "tests/uir_base/test_stage126_nl.py", "tests/test_project_resource_layout.py"]
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage127").glob("*.py"))
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage126").glob("*.py")))
PAPERS = [ROOT / "projects/uir_base/papers/shared_science_127", ROOT / "projects/uir_base/papers/preprints_127"]
SKIP_PARTS = {"__pycache__", "target"}
SKIP_SUFFIX = {".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".blg"}


def main():
    parent = json.loads((TASK / "handoff/PARENT_126.json").read_text())
    records = []
    for base in [TASK] + PAPERS:
        for p in sorted(base.rglob("*")):
            if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix not in SKIP_SUFFIX and p.name != "EVIDENCE_MANIFEST_127.json":
                records.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)})
    calls, hours = {}, {}
    for out in sorted(TASK.rglob("outcomes.jsonl")):
        rows = read_jsonl(out)
        key = str(out.parent.relative_to(TASK))
        calls[key] = sum(o.get("model_calls", 0) for o in rows)
        hours[key] = round(sum(o.get("latency_ms", 0) for o in rows) / 3.6e6, 2)
    audit = TASK / "analysis/scorer_audit/captures.jsonl"
    if audit.exists():
        rows = read_jsonl(audit)
        calls["analysis/scorer_audit (devstral)"] = len(rows)
        hours["analysis/scorer_audit (devstral)"] = round(sum(r.get("latency_ms", 0) for r in rows) / 3.6e6, 2)
    manifest = {"task": 127, "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "parent_manifest": parent["manifest"], "parent_manifest_sha256": parent["sha256"],
                "external_transfers": 0,
                "external_transfer_note": "No external transfer by the executor. Literature checked on public landing pages (read only).",
                "model_calls": calls, "model_call_hours": hours,
                "code": [{"path": c, "sha256": sha(ROOT / c)} for c in CODE if (ROOT / c).exists()],
                "records": records}
    (TASK / "EVIDENCE_MANIFEST_127.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(records), "records;", calls, hours)


if __name__ == "__main__":
    main()
