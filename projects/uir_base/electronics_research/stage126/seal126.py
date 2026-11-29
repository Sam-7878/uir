"""T174: evidence manifest for Task 126 (all result files + code, parent = Task 125 manifest)."""
import hashlib
import json
from datetime import datetime, timezone

from .common import ROOT, TASK, read_jsonl

CODE = (["crates/poa-uir/src/bin/uir_s2_eval.rs", "crates/poa-uir/tests/s2_corpus.rs", "src/uir_common/consensus.py",
         "src/uir_common/contract_s2.py", "src/uir_common/paths.py", "tests/uir_base/test_contract_s2_scope.py",
         "tests/uir_base/test_stage126_nl.py", "tests/test_project_resource_layout.py"]
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage126").glob("*.py")))
SKIP_PARTS = {"__pycache__", "target"}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    parent = json.loads((TASK / "handoff/PARENT_125.json").read_text())
    records = []
    for p in sorted(TASK.rglob("*")):
        if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.name != "EVIDENCE_MANIFEST_126.json":
            records.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)})
    calls = {}
    for out in sorted(TASK.rglob("outcomes.jsonl")):
        if (out.parent / "MERGE_CONFIG.json").exists():
            continue   # merged view of other runs; its calls are counted at the source
        calls[str(out.parent.relative_to(TASK))] = sum(o.get("model_calls", 0) for o in read_jsonl(out))
    manifest = {"task": 126, "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "parent_manifest": parent["parent_manifest"], "parent_manifest_sha256": parent["parent_manifest_sha256"],
                "external_transfers": 0,
                "external_transfer_note": "External AI labelling sheets prepared; no transfer by the executor (D126-2: author-run).",
                "model_calls": calls, "code": [{"path": c, "sha256": sha(ROOT / c)} for c in CODE if (ROOT / c).exists()],
                "records": records}
    (TASK / "EVIDENCE_MANIFEST_126.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(records), "records;", calls)


if __name__ == "__main__":
    main()
