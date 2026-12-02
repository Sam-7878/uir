"""T196: freeze PREREG_128 before any test-sample multi-agent output (writes prereg/PREREG_128_FREEZE.json)."""
from .common128 import ROOT, TASK, read_jsonl, sha, sha_text, utc, write_json
from .fault_llm128 import SYSTEM as GEN_SYSTEM
from . import multiagent128 as M

FILES = ["prereg/PREREG_128.yaml", "data/MA_SAMPLE_128.jsonl", "data/MA_DEV_128.jsonl", "data/SAMPLE_128.md", "design/MULTIAGENT_DESIGN_128.md",
         "design/FAULTS_128.md", "design/SCORER_V2_128.md", "analysis/POWER_128.md", "dev_smoke/DEV_SMOKE_128.md", "handoff/PRECHECK_128.md"]


def main():
    out = TASK / "prereg/PREREG_128_FREEZE.json"
    if out.exists():
        raise SystemExit("already frozen")
    sample = {r["nl_id"] for r in read_jsonl(TASK / "data/MA_SAMPLE_128.jsonl")}
    hits = 0
    for p in TASK.rglob("outcomes.jsonl"):
        hits += sum(1 for r in read_jsonl(p) if r.get("nl_id") in sample)
    if hits:
        raise SystemExit(f"test-sample outputs exist ({hits})")
    y = TASK / "prereg/PREREG_128.yaml"
    now = utc()
    text = y.read_text(encoding="utf-8")
    assert "__FROZEN_AT__" in text
    y.write_text(text.replace("__FROZEN_AT__", now), encoding="utf-8")
    code = sorted((ROOT / "projects/uir_base/electronics_research/stage128").glob("*.py"))
    prompts = {"selector": M.SELECT_SYSTEM, "renderer": M.RENDER_SYSTEM, "review_schema": M.REVIEW_SCHEMA_SYSTEM, "plan_text": M.PLAN_TEXT_SYSTEM,
               "retrieve_text": M.RETRIEVE_TEXT_SYSTEM, "review_text": M.REVIEW_TEXT_SYSTEM, "fault_generator": GEN_SYSTEM}
    write_json(out, {"frozen_at_utc": now, "test_sample_multiagent_outputs_at_freeze": hits,
                     "results_files": {f: sha(TASK / f) for f in FILES},
                     "code_files": {str(p.relative_to(ROOT)): sha(p) for p in code},
                     "prompt_sha256": {k: sha_text(v) for k, v in prompts.items()},
                     "frozen_upstream": {"conditions_nl.py": sha(ROOT / "projects/uir_base/electronics_research/stage126/conditions_nl.py"),
                                         "lexicon.py": sha(ROOT / "projects/uir_base/electronics_research/stage126/lexicon.py"),
                                         "contract_s2.py": sha(ROOT / "src/uir_common/contract_s2.py")}})
    print(now, "frozen;", len(code), "code files")


if __name__ == "__main__":
    main()
