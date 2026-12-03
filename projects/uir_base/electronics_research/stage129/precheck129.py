"""T207: Task 128 handoff — parent link, frozen-file hashes, attack-v2 tests, Task 127 records for the context axis, repository state."""
import json
import re
import subprocess
from collections import Counter

from ..stage128.precheck128 import tree_hash
from .common129 import ROOT, TASK, TASK126, TASK127, TASK128, read_jsonl, sha, utc, write_json

S = "projects/uir_base/electronics_research"


def main():
    man = json.loads((TASK128 / "EVIDENCE_MANIFEST_128.json").read_text())
    sealed_code = {c["path"]: c["sha256"] for c in man["code"]}
    sealed_rec = {r["path"]: r["sha256"] for r in man["records"]}
    f128 = json.loads((TASK128 / "prereg/PREREG_128_FREEZE.json").read_text())
    f128b = json.loads((TASK128 / "prereg/PREREG_128B_FREEZE.json").read_text())
    am1 = json.loads((TASK128 / "prereg/AMENDMENT_128_1_FREEZE.json").read_text())
    f126 = json.loads((TASK126 / "prereg/PREREG_FREEZE_126.json").read_text())
    r128 = "projects/uir_base/results/128_electronics_multiagent_containment_2026_12_03/"
    checks = [
        ("PREREG_128.yaml", TASK128 / "prereg/PREREG_128.yaml", f128["results_files"]["prereg/PREREG_128.yaml"], "PREREG_128_FREEZE"),
        ("PREREG_128B.yaml", TASK128 / "prereg/PREREG_128B.yaml", f128b["results_files"]["prereg/PREREG_128B.yaml"], "PREREG_128B_FREEZE"),
        ("AMENDMENT_128_1.md", TASK128 / "prereg/AMENDMENT_128_1.md", am1["amendment_sha256"], "AMENDMENT_128_1_FREEZE"),
        ("scorer v2", ROOT / f"{S}/stage128/scorer_struct_v2.py", f128["code_files"][f"{S}/stage128/scorer_struct_v2.py"], "PREREG_128_FREEZE"),
        ("analyze128.py", ROOT / f"{S}/stage128/analyze128.py", am1["code_files"][f"{S}/stage128/analyze128.py"], "AMENDMENT_128_1_FREEZE"),
        ("analyze128b.py", ROOT / f"{S}/stage128/analyze128b.py", sealed_code[f"{S}/stage128/analyze128b.py"], "EVIDENCE_MANIFEST_128 (after CSV fix)"),
        ("finite_choice128.py", ROOT / f"{S}/stage128/finite_choice128.py", f128b["code_files"][f"{S}/stage128/finite_choice128.py"], "PREREG_128B_FREEZE"),
        ("lexicon.py", ROOT / f"{S}/stage126/lexicon.py", f126["code_files"][f"{S}/stage126/lexicon.py"], "PREREG_FREEZE_126"),
        ("conditions_nl.py (scorer)", ROOT / f"{S}/stage126/conditions_nl.py", f126["code_files"][f"{S}/stage126/conditions_nl.py"], "PREREG_FREEZE_126"),
    ]
    rows, stop = [], []
    for name, path, frozen, src in checks:
        now = sha(path)
        ok = now == frozen
        rows.append(f"| {name} | `{now[:16]}…` | `{frozen[:16]}…` ({src}) | {'SAME' if ok else 'CHANGED'} |")
        if not ok:
            stop.append(name)
    drift = [p for p, h in sealed_code.items() if (ROOT / p).exists() and sha(ROOT / p) != h]
    if drift:
        stop.append("sealed code drift: " + ", ".join(drift))
    tests = subprocess.run(["../.venv_cuda/bin/python", "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/uir_base/test_stage128_attack_v2.py"],
                           cwd=ROOT, capture_output=True, text=True)
    test_line = [l for l in tests.stdout.splitlines() if "passed" in l or "failed" in l][-1:] or ["no result"]
    if "failed" in test_line[0] or "6 passed" not in test_line[0]:
        stop.append("attack_v2 tests")
    # Task 127 records reusable for the context axis (3-package cell): B1-NL and B5-NL recorded for all three models
    have = Counter()
    for o in read_jsonl(TASK127 / "main_cargo/outcomes.jsonl"):
        if o["condition"] in ("B1-NL", "B5-NL"):
            have[(o["nl_id"], o["condition"])] += 1
    both = sorted({nl for (nl, c), k in have.items() if c == "B5-NL" and k == 3 and have.get((nl, "B1-NL")) == 3})
    log = (TASK127 / "main_cargo/RUN_LOG.md").read_text()
    digests = dict(re.findall(r"model (\S+) digest ([0-9a-f]{64})", log))
    reg = json.loads((ROOT / "projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29/env/MODEL_REGISTRY_125.json").read_text())["models"]
    bad_digest = [m for m, d in digests.items() if m in reg and reg[m]["manifest_digest"] != d]
    opts = Counter()
    with open(TASK127 / "main_cargo/captures.jsonl", encoding="utf-8") as fh:
        for line in fh:
            c = json.loads(line)
            if c["condition"] in ("B1-NL", "B5-NL"):
                o = c["request"]["options"]
                opts[(c["condition"], o.get("temperature"), o.get("seed"), o.get("num_ctx"), c["request"].get("think"))] += 1
    from ..stage127.populations127 import membership, test_items
    pop = Counter(membership(i) for i in test_items("cargo") if i["nl_id"] in set(both))
    sec_hash, sec_n = tree_hash(ROOT / "projects/uir_security")
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    parent = {"parent_task": "128", "manifest": r128 + "EVIDENCE_MANIFEST_128.json", "sha256": sha(TASK128 / "EVIDENCE_MANIFEST_128.json"),
              "recorded_at_utc": utc(), "note": "recorded once; Task 128 is not re-verified or re-sealed by Task 129"}
    write_json(TASK / "handoff/PARENT_128.json", parent)
    write_json(TASK / "handoff/REPO_HASH_BEFORE_129.json", {"at_utc": utc(), "uir_security_filelist_sha256": sec_hash, "uir_security_files": sec_n,
                                                            "git_head": git("rev-parse", "HEAD")})
    write_json(TASK / "handoff/CONTEXT_REUSE_127.json", {"nl_ids_b1_b5_all_models": both, "population": dict(pop),
                                                         "options": {"|".join(map(str, k)): v for k, v in opts.items()}, "digests": digests})
    lines = ["# PRECHECK_129 — Task 128 handoff (T207)", "", f"- Checked at {utc()} (UTC).",
             f"- Parent: `EVIDENCE_MANIFEST_128.json` SHA-256 `{parent['sha256']}` → `handoff/PARENT_128.json`.", "",
             "| frozen item | now | recorded | status |", "|---|---|---|---|", *rows, "",
             f"- All code files recorded in EVIDENCE_MANIFEST_128 unchanged: {'yes' if not drift else 'NO: ' + ', '.join(drift)}.",
             f"- `tests/uir_base/test_stage128_attack_v2.py`: {test_line[0]}.",
             f"- Context axis, 3-package cell: Task 127 Cargo test requests with B1-NL **and** B5-NL recorded for all three models: {len(both)} "
             f"(P1 {pop.get('P1', 0)}, P2 {pop.get('P2', 0)}). Recorded options (condition, temperature, seed, num_ctx, think → calls): "
             + "; ".join(f"{'|'.join(map(str, k))} → {v}" for k, v in sorted(opts.items(), key=str)) + ".",
             f"- Task 127 model digests: {', '.join(f'{m} {d[:12]}…' for m, d in digests.items())}; differing from MODEL_REGISTRY_125: {bad_digest or 'none'}.",
             f"- uir_security file list: {sec_n} files, SHA-256 `{sec_hash}` → `handoff/REPO_HASH_BEFORE_129.json`.",
             f"- git HEAD: `{git('log', '--oneline', '-3')}`".replace("\n", " | "),
             f"- git status (tracked, short): `{git('status', '--short', '--untracked-files=no') or 'clean'}`", "",
             f"**Result: {'STOP — ' + '; '.join(stop) if stop else 'PASS'}**"]
    (TASK / "handoff/PRECHECK_129.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[5:]))
    if stop:
        raise SystemExit("STOP")


if __name__ == "__main__":
    main()
