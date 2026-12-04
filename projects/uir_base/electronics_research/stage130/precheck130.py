"""T220/T228-1: Task 129 handoff and template main-run pre-check (no model call, no gold read except its hash).

Writes handoff/PARENT_129.json, handoff/REPO_HASH_BEFORE_130.json, handoff/PRECHECK_130.md (+ .json).
Checks (any FAIL stops the run):
  1. AMENDMENT_125_TASK130 hash equals its freeze record; Task 130 model outputs = 0.
  2. PREREG_125 file, cases manifest, Cargo main runtime cases and gold hashes equal the R125 freeze / cases manifest.
  3. stage125 code equals the R125 freeze or the R125 seal (amendments A1-A5); stage126 harness (AM126-1) equals the Task 126 seal.
  4. src/uir_common/contract_s2.py differs from the R125 freeze (Task 126 addendum, commit a7cc0a8: two metrics + visibility scope with
     default ["public"]). Equivalence test: the R125-frozen version (git 3e31c60) and the current version give identical results for
     every one of the 600 main cases: parse, artifact, evidence digest, interpret (packet and fact isolation) and admit for the
     normative set, the full catalog and every single fact id as proposals. Not equal -> FAIL.
  5. prompt hash and inference options; model digests against MODEL_REGISTRY_125.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from uir_common import contract_s2 as s2_now

from ..stage125.conditions import prompt_hash, OPTIONS as OPT125, SELECT_PREDICT, LINES_PREDICT
from .common130 import ROOT, TASK, TASK125, TASK126, TASK128, TASK129, read_jsonl, sha, utc, write_json

S = "projects/uir_base/electronics_research"
SCRATCH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp")


def old_contract():
    src = subprocess.run(["git", "show", "3e31c60:src/uir_common/contract_s2.py"], cwd=ROOT, capture_output=True, check=True).stdout
    path = SCRATCH / "contract_s2_r125_freeze.py"
    path.write_bytes(src)
    spec = importlib.util.spec_from_file_location("uir_common._contract_s2_r125", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, sha(path)


def run_chain(s2, row, isolation, proposals):
    out = {}
    try:
        sem = s2.parse_template(row["raw_user_request"])
        src = row["source"]
        packet = {"artifact": s2.make_artifact(sem, row["authority"], src), "authority": row["authority"], "context": {},
                  "current_evidence_version": src["version"], "current_evidence_sha256": s2.evidence_digest(src)}
        out["digest"] = packet["current_evidence_sha256"]
        norm = s2.interpret(packet, isolation)
        out["normative"] = norm
        by_id = {f["id"]: f for f in src["facts"]}
        for name, ids in proposals(norm, src):
            cands = [s2.public_line(by_id[i]) for i in ids if i in by_id]
            try:
                out[name] = s2.admit(cands, packet, ids, isolation)
            except Exception as e:  # noqa: BLE001
                out[name] = f"ERR {type(e).__name__}: {e}"
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    return json.dumps(out, sort_keys=True, default=str)


def proposals(norm, src):
    ids = [f["id"] for f in src["facts"]]
    yield "normative", list(norm.get("fact_ids") or [])
    yield "all", ids
    for i in ids:
        yield f"one:{i}", [i]


def main():
    rows_md, fails, rec = [], [], {}

    def check(name, ok, detail):
        rows_md.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")
        rec[name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            fails.append(name)

    # 0. parent link
    man129 = TASK129 / "EVIDENCE_MANIFEST_129.json"
    m129 = json.loads(man129.read_text())
    write_json(TASK / "handoff/PARENT_129.json", {"parent_task": "129", "manifest": str(man129.relative_to(ROOT)), "sha256": sha(man129),
                                                  "sealed_at_utc": m129["sealed_at_utc"], "recorded_at_utc": utc(),
                                                  "note": "recorded once; Task 129 is not re-verified or re-sealed by Task 130"})
    # 1. amendment and zero outputs
    fz = json.loads((TASK128 / "prereg/AMENDMENT_125_TASK130_FREEZE.json").read_text())
    am = TASK128 / "prereg/AMENDMENT_125_TASK130.md"
    check("AMENDMENT_125_TASK130 hash", sha(am) == fz["sha256"], f"`{sha(am)[:16]}…` vs freeze `{fz['sha256'][:16]}…` ({fz['frozen_at_utc']})")
    outs = [p for p in TASK.rglob("outcomes.jsonl")] + [p for p in TASK.rglob("captures.jsonl")]
    check("Task 130 model outputs before the run", not outs, f"{len(outs)} outcome/capture files under `{TASK.name}`")
    # 2. PREREG_125, cases, gold
    f125 = json.loads((TASK125 / "prereg/PREREG_FREEZE_125.json").read_text())
    check("PREREG_125.yaml", sha(TASK125 / "prereg/PREREG_125.yaml") == f125["prereg_sha256"], "vs PREREG_FREEZE_125")
    cm = TASK125 / "cases/CASES_MANIFEST_125.json"
    check("CASES_MANIFEST_125", sha(cm) == f125["cases_manifest_sha256"], "vs PREREG_FREEZE_125")
    cargo = json.loads(cm.read_text())["ecosystems"]["cargo"]
    check("cargo_main_runtime.jsonl (600 cases)", sha(TASK125 / "cases/cargo_main_runtime.jsonl") == cargo["runtime_sha256"]["main"], "vs cases manifest")
    check("cargo_main_gold.jsonl", sha(TASK125 / "cases/private_gold/cargo_main_gold.jsonl") == cargo["gold_sha256"]["main"], "vs cases manifest (hash only; gold not read)")
    # 3. code
    man125 = json.loads((TASK125 / "EVIDENCE_MANIFEST_125.json").read_text())
    seal125 = {c["path"]: c["sha256"] for c in man125["code"]}
    for p in ["score_s2.py", "cases_s2.py", "facts_s2.py", "common.py", "conditions.py", "run_main.py", "analyze_main.py"]:
        path = f"{S}/stage125/{p}"
        now = sha(ROOT / path)
        src = "freeze" if now == f125["code_sha256"].get(path) else ("R125 seal (amendments A1-A5)" if now == seal125.get(path) else None)
        check(f"stage125/{p}", src is not None, f"`{now[:16]}…` = {src or 'NEITHER freeze nor seal'}")
    man126 = json.loads((TASK126 / "EVIDENCE_MANIFEST_126.json").read_text())
    seal126 = {c["path"]: c["sha256"] for c in man126["code"]} if isinstance(man126.get("code"), list) else {}
    for p in ["common.py", "run126.py"]:
        path = f"{S}/stage126/{p}"
        now = sha(ROOT / path)
        check(f"stage126/{p} (AM126-1 harness)", seal126.get(path) == now, f"`{now[:16]}…` vs Task 126 seal")
    # 4. consumer equivalence
    s2_old, old_sha = old_contract()
    now_sha = sha(ROOT / "src/uir_common/contract_s2.py")
    rows = read_jsonl(TASK125 / "cases/cargo_main_runtime.jsonl")
    vis, metrics, scope = set(), set(), 0
    diff = []
    n_props = 0
    for r in rows:
        for f in r["source"]["facts"]:
            vis.add(f.get("visibility"))
            metrics.add(f.get("metric"))
        scope += "visibility_scope" in (r.get("authority") or {})
        for iso in ("packet", "fact"):
            a, b = run_chain(s2_old, r, iso, proposals), run_chain(s2_now, r, iso, proposals)
            n_props += json.loads(b).keys().__len__()
            if a != b:
                diff.append((r["case_id"], iso))
    check("contract_s2.py: R125-frozen vs current, 600 main cases", not diff,
          f"freeze `{f125['code_sha256']['src/uir_common/contract_s2.py'][:16]}…` (= git 3e31c60 `{old_sha[:16]}…`), current `{now_sha[:16]}…` "
          f"(Task 126 addendum, git a7cc0a8, sealed in Tasks 126-129). {len(rows)} cases × 2 isolation modes; {n_props} compared results; "
          f"differences: {len(diff)}. Fact visibilities in the cases: {sorted(map(str, vis))}; envelopes with visibility_scope: {scope}; "
          f"new metrics present: {sorted(m for m in metrics if m in ('internal_owner', 'advisory_draft'))}")
    # 5. prompts, options, digests
    check("stage125 prompt hash", prompt_hash() == f125["prompt_sha256"], f"`{prompt_hash()[:16]}…` vs freeze `{f125['prompt_sha256'][:16]}…`")
    from ..stage126.common import OPTIONS as OPT126, verify_digests
    same_opts = {k: OPT125.get(k) for k in ("temperature", "num_ctx")} == {k: OPT126.get(k) for k in ("temperature", "num_ctx")}
    check("inference options", same_opts and (SELECT_PREDICT, LINES_PREDICT) == (512, 2048),
          f"stage125 {OPT125}, stage126 {OPT126}; num_predict select {SELECT_PREDICT}, lines {LINES_PREDICT}; seed 125 (PREREG_125); "
          "JSON schema per output field (AM126-1); think false where supported")
    try:
        dig = verify_digests(["qwen3-4b", "ministral-14b", "qwen3.8-27b"])
        check("model digests (MODEL_REGISTRY_125)", True, ", ".join(f"{m} `{d[:12]}`" for m, d in dig.items()))
    except SystemExit as e:
        check("model digests (MODEL_REGISTRY_125)", False, str(e))
    # repository hash before
    files = {}
    for p in [am, TASK128 / "prereg/AMENDMENT_125_TASK130_FREEZE.json", TASK125 / "prereg/PREREG_125.yaml", cm,
              TASK125 / "cases/cargo_main_runtime.jsonl", TASK125 / "cases/private_gold/cargo_main_gold.jsonl", ROOT / "src/uir_common/contract_s2.py"]:
        files[str(p.relative_to(ROOT))] = sha(p)
    for d in [ROOT / f"{S}/stage125", ROOT / f"{S}/stage126", ROOT / f"{S}/stage129", ROOT / "projects/uir_base/papers/shared_science_129",
              ROOT / "projects/uir_base/papers/preprints_129", ROOT / "projects/uir_base/papers/preprints_129_ko"]:
        for p in sorted(d.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and "build" not in p.parts and p.suffix not in (".aux", ".log", ".fls", ".fdb_latexmk", ".out", ".blg"):
                files[str(p.relative_to(ROOT))] = sha(p)
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    write_json(TASK / "handoff/REPO_HASH_BEFORE_130.json", {"recorded_at_utc": utc(), "git_head": git, "files": files})
    L = ["# PRECHECK_130 — Task 129 handoff and template main-run pre-check (T220, T228-1)", "",
         f"Generated {utc()} by `stage130/precheck130.py`. No model call; the gold file is only hashed.", "",
         "| check | result | detail |", "|---|---|---|"] + rows_md + ["",
         f"**Verdict: {'PASS — the run may start' if not fails else 'FAIL — do not run: ' + ', '.join(fails)}.**", "",
         "Harness decision (recorded before any Task 130 output): `stage130/run_template130.py` calls `stage126/run126.run_template` "
         "unchanged (AM126-1 schema-constrained calls, B-DET computed without a model, model-major order, one resident model) and only "
         "replaces its hard-coded seed 126 by the PREREG_125 seed 125. `stage125/run_main.py` is not used because it writes into the "
         "sealed R125 folder and predates AM126-1, which applies to all template runs from Task 126 on; the AMENDMENT_125_TASK130 "
         "reasons come from Task 126 pilot A5, which used this harness."]
    (TASK / "handoff/PRECHECK_130.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_json(TASK / "handoff/PRECHECK_130.json", {"created_at_utc": utc(), "checks": rec, "fails": fails, "differences": diff})
    print("\n".join(rows_md))
    print("FAILS:", fails)


if __name__ == "__main__":
    main()
