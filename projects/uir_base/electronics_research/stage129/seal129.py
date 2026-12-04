"""T219: evidence manifest for Task 129 (all result files + code + manuscript workspaces; parent = Task 128 manifest)."""
import json
from datetime import datetime, timezone

from .common129 import ROOT, TASK, TASK128, read_jsonl, sha

CODE = (["src/uir_common/consensus.py", "src/uir_common/contract_s2.py"]
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests/uir_base").glob("test_stage129_*.py"))
        + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "projects/uir_base/electronics_research/stage129").glob("*.py")))
PAPERS = [ROOT / "projects/uir_base/papers/shared_science_129", ROOT / "projects/uir_base/papers/preprints_129",
          ROOT / "projects/uir_base/papers/preprints_129_ko"]
SKIP_PARTS = {"__pycache__"}
SKIP_SUFFIX = {".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".blg", ".ttf"}
NAME = "EVIDENCE_MANIFEST_129.json"


def calls_and_hours(path, exclude=None):
    rows = read_jsonl(path)
    if exclude:   # AM128-2 stores: rows copied byte for byte from the sealed R128 store are not new calls
        rows = [o for o in rows if json.dumps(o, sort_keys=True) not in exclude]
    n = sum(len([k for k in (o.get("call_kinds") or []) if k != "REUSED"]) for o in rows)
    h = sum(o.get("latency_ms") or 0 for o in rows) / 3.6e6
    return n, round(h, 2)


def main():
    parent = json.loads((TASK / "handoff/PARENT_128.json").read_text())
    records = []
    for base in [TASK] + PAPERS:
        for p in sorted(base.rglob("*")):
            if p.is_file() and not (SKIP_PARTS & set(p.parts)) and p.suffix not in SKIP_SUFFIX and p.name != NAME:
                records.append({"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)})
    calls, hours = {}, {}
    sealed = {json.dumps(o, sort_keys=True) for run in ("main_ma", "dev_smoke") for o in read_jsonl(TASK128 / run / "outcomes.jsonl")}
    for out in sorted(TASK.rglob("outcomes.jsonl")):
        key = str(out.parent.relative_to(TASK))
        if key in ("rerun128", "rerun128_det") or key.startswith("dev_smoke_rerun"):
            calls[key + " (new calls only)"], hours[key + " (new calls only)"] = calls_and_hours(out, sealed)
        else:
            calls[key], hours[key] = calls_and_hours(out)
    for cap in sorted((TASK / "data").rglob("*_CAPTURES.jsonl")):
        calls[f"{cap.relative_to(TASK)} (devstral, generator + judge per slot)"] = 2 * len(read_jsonl(cap))
    prereg = {p.name: sha(p) for p in sorted((TASK / "prereg").glob("*")) if p.is_file()}
    manifest = {"task": 129, "sealed_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "parent_manifest": parent["manifest"], "parent_manifest_sha256": parent["sha256"],
                "external_transfers": 0,
                "external_transfer_note": "No external transfer of project content (no push, e-mail, upload or external AI).",
                "prereg": prereg,
                "dictionary_decision": json.loads((TASK / "analysis/DICT_129.json").read_text())["decision"]["decision"],
                "model_calls": calls, "model_call_hours": hours,
                "code": [{"path": c, "sha256": sha(ROOT / c)} for c in CODE if (ROOT / c).exists()],
                "records": records}
    (TASK / NAME).write_text(json.dumps(manifest, indent=1) + "\n")
    print(len(records), "records;", json.dumps(calls), json.dumps(hours))


if __name__ == "__main__":
    main()
