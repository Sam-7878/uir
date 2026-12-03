"""T203: evidence manifest for Task 128 (all result files + code + manuscript workspace; parent = Task 127 manifest)."""
import json
from datetime import datetime, timezone

from .common128 import ROOT, TASK, read_jsonl, sha

CODE = (["src/uir_common/consensus.py", "src/uir_common/contract_s2.py"]
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests/uir_base").glob("test_stage128_*.py"))
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage128").glob("*.py")))
PAPERS = [ROOT / "projects/uir_base/papers/shared_science_128", ROOT / "projects/uir_base/papers/preprints_128"]
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIX = {".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".blg"}


def calls_and_hours(path):
    rows = read_jsonl(path)
    n = sum(len(o.get("call_kinds") or []) for o in rows)
    h = sum(o.get("latency_ms", 0) for o in rows) / 3.6e6
    return n, round(h, 2)


def main():
    parent = json.loads((TASK / "handoff/PARENT_127.json").read_text())
    records = []
    for base in [TASK] + PAPERS:
        for p in sorted(base.rglob("*")):
            if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix not in SKIP_SUFFIX and p.name != "EVIDENCE_MANIFEST_128.json":
                records.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)})
    calls, hours = {}, {}
    for out in sorted(TASK.rglob("outcomes.jsonl")):
        key = str(out.parent.relative_to(TASK))
        calls[key], hours[key] = calls_and_hours(out)
    for name in ("OOS_128_CAPTURES.jsonl", "OOS_DEV_128_CAPTURES.jsonl", "oos_attempt1/OOS_128_CAPTURES.jsonl"):
        p = TASK / "data" / name
        if p.exists():
            calls[f"data/{name} (devstral, 2 calls per slot)"] = 2 * len(read_jsonl(p))
    manifest = {"task": 128, "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "parent_manifest": parent["manifest"], "parent_manifest_sha256": parent["sha256"],
                "external_transfers": 0,
                "external_transfer_note": "No external transfer of project content. Literature read from public pages (arXiv, ACL Anthology) "
                                          "through a fetch tool; only the public URLs were requested.",
                "prereg": {"PREREG_128": sha(TASK / "prereg/PREREG_128.yaml"), "PREREG_128B": sha(TASK / "prereg/PREREG_128B.yaml"),
                           "AMENDMENT_128_1": sha(TASK / "prereg/AMENDMENT_128_1.md")},
                "model_calls": calls, "model_call_hours": hours,
                "code": [{"path": c, "sha256": sha(ROOT / c)} for c in CODE if (ROOT / c).exists()],
                "records": records}
    (TASK / "EVIDENCE_MANIFEST_128.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(records), "records;", json.dumps(calls), json.dumps(hours))


if __name__ == "__main__":
    main()
