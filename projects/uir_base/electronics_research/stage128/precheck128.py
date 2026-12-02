"""T189: Task 127 handoff checks (no re-sealing of Task 127).

1. Parent link: SHA-256 of EVIDENCE_MANIFEST_127.json -> handoff/PARENT_127.json.
2. Frozen files unchanged: PREREG_126 (PREREG_FREEZE_126), AMENDMENTS_127 (AMENDMENTS_127_FREEZE), free-text scorer conditions_nl.py,
   validator lexicon.py, planner prompt v2 (PLANNER_SYSTEM text).
3. Reuse of the Task 127 planner proposals (UIR-NL-1, main_cargo): every capture must carry the frozen planner prompt, temperature 0,
   seed 126, num_ctx 16384, thinking off, the schema; the model digests in RUN_LOG.md must equal MODEL_REGISTRY_125.
4. Repository hygiene (review R10): file-list hash of projects/uir_security, git status and git log -3.
"""
import hashlib
import json
import re
import subprocess

from ..stage126.conditions_nl import PLANNER_SYSTEM
from .common128 import ROOT, TASK, TASK126, TASK127, sha, sha_text, utc, write_json

SCORER = "projects/uir_base/electronics_research/stage126/conditions_nl.py"
LEXICON = "projects/uir_base/electronics_research/stage126/lexicon.py"


def tree_hash(base):
    """File list (relative path and size) hashed; uses find because per-file stat from Python is slow on drvfs (60k files)."""
    out = subprocess.run(["find", ".", "-type", "f", "-not", "-path", "*/__pycache__/*", "-printf", "%P\t%s\n"], cwd=base,
                         capture_output=True, text=True, check=True).stdout
    lines = sorted(out.splitlines())
    return hashlib.sha256("\n".join(lines).encode()).hexdigest(), len(lines)


def main():
    stop, notes = [], []
    f126 = json.loads((TASK126 / "prereg/PREREG_FREEZE_126.json").read_text())
    f127 = json.loads((TASK127 / "prereg/AMENDMENTS_127_FREEZE.json").read_text())
    checks = [("PREREG_126.yaml", sha(TASK126 / "prereg/PREREG_126.yaml"), f126["results_files"]["prereg/PREREG_126.yaml"]),
              ("AMENDMENTS_127.md", sha(TASK127 / "prereg/AMENDMENTS_127.md"), f127["results_files"]["prereg/AMENDMENTS_127.md"]),
              ("scorer conditions_nl.py", sha(ROOT / SCORER), f126["code_files"][SCORER]),
              ("validator lexicon.py", sha(ROOT / LEXICON), f126["code_files"][LEXICON])]
    rows = []
    for name, now, frozen in checks:
        ok = now == frozen
        rows.append(f"| {name} | `{now[:16]}…` | `{frozen[:16]}…` | {'SAME' if ok else 'CHANGED'} |")
        if not ok:
            stop.append(name)
    planner_hash = sha_text(PLANNER_SYSTEM)
    reg = json.loads((ROOT / "projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29/env/MODEL_REGISTRY_125.json").read_text())["models"]
    log = (TASK127 / "main_cargo/RUN_LOG.md").read_text()
    digests = dict(re.findall(r"model (\S+) digest ([0-9a-f]{64})", log))
    bad_digest = [m for m, d in digests.items() if m in reg and reg[m]["manifest_digest"] != d]
    n, bad, trunc = 0, [], []
    with open(TASK127 / "main_cargo/captures.jsonl", encoding="utf-8") as fh:
        for line in fh:
            c = json.loads(line)
            if c["condition"] != "UIR-NL-1":
                continue
            n += 1
            r = c["request"]
            o = r["options"]
            if (r["messages"][0]["content"] != PLANNER_SYSTEM or o.get("temperature") != 0 or o.get("seed") != 126
                    or o.get("num_ctx") != 16384 or r.get("think") not in (False, None)):
                bad.append(c["case_id"])
            elif c["done_reason"] != "stop":
                trunc.append(f"{c['model']}:{c['case_id']}")   # deterministic at temperature 0: a re-call would reproduce it; reused as recorded (fail-closed)
    reuse = not bad_digest and not bad and n == 3 * 1303
    if not reuse:
        stop.append("planner reuse")
    sec_hash, sec_n = tree_hash(ROOT / "projects/uir_security")
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    parent = {"parent_task": "127", "manifest": "projects/uir_base/results/127_electronics_nl_main_run_2026_12_01/EVIDENCE_MANIFEST_127.json",
              "sha256": sha(TASK127 / "EVIDENCE_MANIFEST_127.json"), "recorded_at_utc": utc(),
              "note": "recorded once; Task 127 is not re-verified or re-sealed by Task 128"}
    write_json(TASK / "handoff/PARENT_127.json", parent)
    write_json(TASK / "handoff/REPO_HASH_BEFORE_128.json", {"at_utc": utc(), "uir_security_filelist_sha256": sec_hash, "uir_security_files": sec_n,
                                                            "git_head": git("rev-parse", "HEAD")})
    lines = ["# PRECHECK_128 — Task 127 handoff (T189)", "", f"- Checked at {utc()} (UTC).",
             f"- Parent: `EVIDENCE_MANIFEST_127.json` SHA-256 `{parent['sha256']}` → `handoff/PARENT_127.json`.", "",
             "| frozen item | now | frozen | status |", "|---|---|---|---|", *rows, "",
             f"- Planner prompt v2 (`PLANNER_SYSTEM`) SHA-256 `{planner_hash}`.",
             f"- Task 127 planner proposals (`main_cargo`, UIR-NL-1): {n} captures; prompt/options mismatches: {len(bad)}; truncated (reused as recorded, fail-closed): {trunc or 'none'}; model digests in RUN_LOG: "
             f"{', '.join(f'{m} {d[:12]}…' for m, d in digests.items())}; digests differing from MODEL_REGISTRY_125: {bad_digest or 'none'}.",
             f"- **Reuse of the recorded planner proposals: {'ALLOWED' if reuse else 'NOT ALLOWED — re-call the planner'}** (same prompt, temperature 0, seed 126, num_ctx 16384, thinking off, same digests).",
             f"- uir_security file list: {sec_n} files, SHA-256 `{sec_hash}` (sizes and paths) → `handoff/REPO_HASH_BEFORE_128.json`.",
             f"- git HEAD: `{git('log', '--oneline', '-3')}`".replace("\n", " | "),
             f"- git status (tracked files, short): `{git('status', '--short', '--untracked-files=no') or 'clean'}`", "",
             f"**Result: {'STOP — ' + ', '.join(stop) if stop else 'PASS'}**"]
    (TASK / "handoff/PRECHECK_128.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[5:]))
    if stop:
        raise SystemExit("STOP")


if __name__ == "__main__":
    main()
