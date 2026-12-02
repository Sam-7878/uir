"""T204-5 (128b): freeze PREREG_128B — hashes of code, prompts, samples and OOS set, the dev-fixed P-J tau/delta, and a check that no
128b test output exists yet. Refuses to freeze if rigid_main/ already holds outputs or the OOS set is incomplete."""
import json

from .common128 import ROOT, TASK, read_jsonl, sha, sha_text, utc, write_json
from .planner_variants128 import VARIANT_DIFF, prompt_texts
from .oos128 import prompt_texts as oos_prompts

CODE = ["planner_variants128.py", "finite_choice128.py", "oos128.py", "rigid_sample128.py", "run128b.py", "analyze128b.py", "freeze128b.py"]
FILES = ["prereg/PREREG_128B.yaml", "design/RIGIDITY_DESIGN_128.md", "design/FINITE_CHOICE_BACKEND_128.md", "data/RIGID_SAMPLE_128.jsonl",
         "data/RIGID_DEV_128.jsonl", "data/OOS_128.jsonl", "data/OOS_DEV_128.jsonl", "data/OOS_128_CHECK.md",
         "rigid_dev_smoke/RIGID_DEV_SMOKE_128.md"]


def main():
    main_out = TASK / "rigid_main/outcomes.jsonl"
    n_out = len(read_jsonl(main_out)) if main_out.exists() else 0
    if n_out:
        raise SystemExit(f"refuse: {n_out} 128b test outputs already exist")
    oos = read_jsonl(TASK / "data/OOS_128.jsonl")
    if len(oos) != 120:
        raise SystemExit(f"refuse: OOS-128 has {len(oos)} sentences, expected 120")
    dev = json.loads((TASK / "rigid_dev_smoke/RIGID_DEV_SUMMARY_128.json").read_text())
    stage = ROOT / "projects/uir_base/electronics_research/stage128"
    rec = {"frozen_at_utc": utc(), "test_outputs_128b_at_freeze": 0,
           "pj_tau_delta": dev["taus"],
           "code_files": {f"projects/uir_base/electronics_research/stage128/{c}": sha(stage / c) for c in CODE},
           "prompt_sha256": {k: sha_text(v) for k, v in {**prompt_texts(), **oos_prompts()}.items()},
           "variant_diff": VARIANT_DIFF,
           "results_files": {f: sha(TASK / f) for f in FILES},
           "sample_sizes": {"test": len(read_jsonl(TASK / "data/RIGID_SAMPLE_128.jsonl")), "oos": len(oos)},
           "frozen_upstream_128a": sha(TASK / "prereg/PREREG_128_FREEZE.json")}
    write_json(TASK / "prereg/PREREG_128B_FREEZE.json", rec)
    print(json.dumps({"frozen_at_utc": rec["frozen_at_utc"], "taus": rec["pj_tau_delta"]}))


if __name__ == "__main__":
    main()
