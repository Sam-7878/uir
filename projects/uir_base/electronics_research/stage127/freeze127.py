"""T177: freeze AMENDMENTS_127 before any test-split model output (writes prereg/AMENDMENTS_127_FREEZE.json).

Refuses to freeze if any Task 127 output file contains a test-split item, or if the file was frozen before.
"""
from .common127 import ROOT, TASK, TASK126, read_jsonl, sha, utc, write_json

CODE = ["conditions_b5.py", "validator_r.py", "run127.py", "populations127.py", "precheck127.py", "common127.py", "freeze127.py",
        "am127_4_dev_effect.py", "b5_smoke127.py"]
STAGE = "projects/uir_base/electronics_research/stage127/"
FROZEN_126 = ["projects/uir_base/electronics_research/stage126/conditions_nl.py", "projects/uir_base/electronics_research/stage126/lexicon.py",
              "projects/uir_base/electronics_research/stage126/policy.py", "src/uir_common/consensus.py", "src/uir_common/contract_s2.py"]


def main():
    out = TASK / "prereg/AMENDMENTS_127_FREEZE.json"
    if out.exists():
        raise SystemExit("already frozen")
    test_ids = {i["nl_id"] for i in read_jsonl(TASK126 / "frontend/NL_SET_126.jsonl") if i["split"] == "test"}
    hits = sum(1 for p in TASK.rglob("*.jsonl") for r in read_jsonl(p) if r.get("nl_id") in test_ids)
    if hits:
        raise SystemExit(f"test-split outputs exist ({hits}); amendments can no longer be added")
    md = TASK / "prereg/AMENDMENTS_127.md"
    now = utc()
    text = md.read_text(encoding="utf-8")
    assert "__FROZEN_AT__" in text
    md.write_text(text.replace("__FROZEN_AT__", now), encoding="utf-8")
    record = {"frozen_at_utc": now, "test_split_outputs_at_freeze": hits,
              "frozen_by": "executor (AI-assisted) under the author's instruction of 2026-11-30 (D127-1..4 defaults, D127-5 AI-only)",
              "results_files": {f: sha(TASK / f) for f in ["prereg/AMENDMENTS_127.md", "analysis/AM127_4_DEV_EFFECT.md",
                                                           "b5_dev_smoke/B5_DEV_SMOKE_127.md", "handoff/PRECHECK_127.md"]},
              "code_files": {STAGE + f: sha(ROOT / (STAGE + f)) for f in CODE},
              "unchanged_frozen_126": {f: sha(ROOT / f) for f in FROZEN_126},
              "prereg_126_sha256": sha(TASK126 / "prereg/PREREG_126.yaml")}
    write_json(out, record)
    print(now, "frozen;", len(record["code_files"]), "code files")


if __name__ == "__main__":
    main()
