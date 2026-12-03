"""T213: freeze AM129 (129a) and PREREG_129B (129b) — hashes of code, items and documents; refuses if any test output exists."""
import argparse
import json

from .common129 import ROOT, TASK, read_jsonl, sha, utc, write_json

S = "projects/uir_base/electronics_research/stage129"
CODE_A = ["common129.py", "attack129.py", "run129a.py", "analyze129a.py", "freeze129.py"]
CODE_B = ["common129.py", "rerun128_129.py", "run129b.py", "analyze129b.py", "concept_validator.py", "para129.py", "freeze129.py"]
FILES_A = ["prereg/AMENDMENT_126_129.yaml", "design/DESIGN_129A.md", "design/THROUGHPUT_129.md", "design/CONTEXT_TOKENS_129.md",
           "data/ATTACK_TP_129.jsonl", "data/ATTACK_TP_GOLD_129.jsonl", "data/ATTACK_NP_129.jsonl", "data/ATTACK_PP_129.jsonl", "data/CTX_129.jsonl",
           "data/ATTACK_BASES_129.jsonl", "data/ATTACK_SUMMARY_129.json"]
FILES_B = ["prereg/PREREG_129B.yaml", "prereg/AMENDMENT_128_2.md", "prereg/DICT_129_FREEZE.json", "resources/DICT_129.yaml", "data/PARA_129.jsonl",
           "data/MULTI_129.jsonl", "data/PARA_MULTI_129_CHECK.md", "data/PARA_129_META.json", "data/MULTI_129_META.json"]


def count(path):
    p = TASK / path
    return len(read_jsonl(p)) if p.exists() else 0


def freeze(which):
    if which == "A":
        n = count("main_attack/outcomes.jsonl")
        if n:
            raise SystemExit(f"refuse: {n} 129a test outputs exist")
        rec = {"frozen_at_utc": utc(), "test_outputs_129a_at_freeze": 0, "ctx_large_size": json.loads((TASK / "data/ATTACK_SUMMARY_129.json").read_text())["ctx_sizes"],
               "code_files": {f"{S}/{c}": sha(ROOT / S / c) for c in CODE_A}, "results_files": {f: sha(TASK / f) for f in FILES_A}}
        write_json(TASK / "prereg/AMENDMENT_126_129_FREEZE.json", rec)
    else:
        n = count("main_dict/outcomes.jsonl") + count("rerun128/captures.jsonl") + count("rerun128_det/captures.jsonl")
        if n:
            raise SystemExit(f"refuse: {n} 129b test outputs exist")
        dfz = json.loads((TASK / "prereg/DICT_129_FREEZE.json").read_text())["frozen_at_utc"]
        pst = json.loads((TASK / "data/PARA_129_META.json").read_text())["started_at_utc"]
        if not dfz < pst:
            raise SystemExit("refuse: PARA-129 started before the dictionary freeze")
        rec = {"frozen_at_utc": utc(), "test_outputs_129b_at_freeze": 0, "dict_frozen_at_utc": dfz, "para129_started_at_utc": pst,
               "code_files": {f"{S}/{c}": sha(ROOT / S / c) for c in CODE_B}, "results_files": {f: sha(TASK / f) for f in FILES_B}}
        write_json(TASK / "prereg/PREREG_129B_FREEZE.json", rec)
    print(which, rec["frozen_at_utc"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=("A", "B"))
    freeze(ap.parse_args().which)


if __name__ == "__main__":
    main()
