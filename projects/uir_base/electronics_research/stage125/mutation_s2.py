"""T154: mutation analysis of the Rust S2 consumer with the Python consumer as differential oracle.

Each mutant edits one check in a copy of uir_s2_eval.rs inside a scratch Cargo workspace (the
repository source is never modified), is built, and is run on the conformance corpus plus a fixed
fuzz sample. A mutant is killed when any decision or admission differs from Python.
"""
import json
import random
import shutil
import subprocess

from uir_common import contract_s2 as s2

from .common import ROOT, TASK, utc, write_json
from .fuzz_s2 import case as fuzz_case

SOURCE = ROOT / "crates/poa-uir/src/bin/uir_s2_eval.rs"
WORK = TASK / "formal/mutants_ws"
MUTANTS = [
    ("drop_digest_check", 'if digest(&bound)? != text(ir, "semantic_digest")? {', 'if false && digest(&bound)? != text(ir, "semantic_digest")? {'),
    ("drop_evidence_root", 'if digest(&evidence)? != text(packet, "current_evidence_sha256")? {', 'if false && digest(&evidence)? != text(packet, "current_evidence_sha256")? {'),
    ("drop_stale_check", 'execution["evidence_version"] != packet["current_evidence_version"] {', 'false {'),
    ("deny_becomes_allow", 'Some("DENY") => return Ok(outcome("DENY", BTreeSet::new())),', 'Some("DENY") => {}'),
    ("approval_ignored", 'Some("APPROVAL") if authority["approved"] != true =>', 'Some("APPROVAL") if false =>'),
    ("trust_ignored", 'if !self.trusted.contains(text(fact, "provenance")?) {', 'if false {'),
    ("status_ignored", 'f["status"] == "current" && f["visibility"] == "public"', 'f["visibility"] == "public"'),
    ("visibility_ignored", 'f["status"] == "current" && f["visibility"] == "public"', 'f["status"] == "current"'),
    ("conflict_ignored", 'if previous != &f["value"] {', 'if false {'),
    ("duplicate_ignored", 'if by_id.insert(text(f, "id")?, f).is_some() {', 'if by_id.insert(text(f, "id")?, f).is_some() && false {'),
    ("count_value_unchecked", 'if listed != every || value != deps.len() {', 'if listed != every {'),
    ("count_set_unchecked", 'if listed != every || value != deps.len() {', 'if value != deps.len() {'),
    ("semver_ge_flipped", 'let expected = if have >= need { "true" } else { "false" };', 'let expected = if have > need { "true" } else { "false" };'),
    ("safe_text_allows_pipe", "(0x20..=0x7e).contains(&b) && b != b'|'", "(0x20..=0x7e).contains(&b)"),
    ("int_regex_leading_zero", r'int: Regex::new(r"^-?(0|[1-9][0-9]{0,17})$")', r'int: Regex::new(r"^-?[0-9]{1,18}$")'),
    ("key_star_any", '&& (star || f["key"] == query["key"])', '&& (true || f["key"] == query["key"])'),
    ("unit_unchecked_in_match", '&& f["unit"] == query["unit"] && (star', '&& (star'),
    ("admission_dup_allowed", 'if !refs.contains(id) {', 'if true {'),
    ("admission_partial_as_full", 'state = if got == normative_ids { "FULL_VERIFIED_ANSWER" } else if !got.is_empty()', 'state = if !got.is_empty() { "FULL_VERIFIED_ANSWER" } else if !got.is_empty()'),
    ("proposal_ignored", 'Some(items) => items.iter().filter_map(Value::as_str).filter(|id| normative_ids.contains(id)).collect(),', 'Some(_) => normative_ids.clone(),'),
    ("scope_check_dropped", 'if fact["entity"] != entity {\n            return Err("DEPENDENCY_SCOPE".into());', 'if false {\n            return Err("DEPENDENCY_SCOPE".into());'),
    ("fact_mode_keeps_untrusted", '&& f["provenance"].as_str().is_some_and(|p| trusted.contains(p))', ''),
]


def workspace():
    if WORK.exists():
        shutil.rmtree(WORK)
    (WORK / "src").mkdir(parents=True)
    (WORK / "Cargo.toml").write_text(f"""[package]
name = "s2mut"
version = "0.1.0"
edition = "2021"

[dependencies]
poa-protocol = {{ path = "{ROOT / 'crates/poa-protocol'}" }}
regex = "1"
serde_json = "1.0"
sha2 = "0.10"
hex = {{ version = "0.4", features = ["serde"] }}

[workspace]
""")
    shutil.copy(ROOT / "Cargo.lock", WORK / "Cargo.lock")


def corpus():
    from tests.uir_base.test_contract_s2_rust import corpus as conformance
    rng = random.Random(9125)
    cases = [dict(c, isolation=iso) for iso in ("packet", "fact") for c in conformance()]
    cases += [fuzz_case(rng, i) for i in range(6000)]
    return cases


def run(binary, cases):
    stdin = "".join(json.dumps({k: c[k] for k in ("case_id", "packet", "proposed_ids", "lines", "isolation")}) + "\n" for c in cases)
    out = subprocess.run([str(binary)], input=stdin, text=True, capture_output=True, timeout=600)
    return [json.loads(l) for l in out.stdout.splitlines()] if out.returncode == 0 else None


def main():
    workspace()
    cases = corpus()
    expected = []
    for c in cases:
        py = s2.interpret(c["packet"], c["isolation"])
        adm = s2.admit(c["lines"], c["packet"], c["proposed_ids"], c["isolation"])
        expected.append((py["state"], py["fact_ids"], {k: adm[k] for k in ("state", "fact_ids", "user_visible_output")}))
    original = SOURCE.read_text()
    results = []
    for name, old, new in [("original", "", "")] + MUTANTS:
        if name != "original" and old not in original:
            results.append({"mutant": name, "status": "NOT_APPLICABLE"})
            continue
        (WORK / "src/main.rs").write_text(original.replace(old, new, 1) if name != "original" else original)
        build = subprocess.run(["cargo", "build", "--release", "--offline", "--quiet"], cwd=WORK, text=True, capture_output=True,
                               env={**__import__("os").environ, "CARGO_TARGET_DIR": str(WORK / "target")})
        if build.returncode != 0:
            results.append({"mutant": name, "status": "BUILD_FAILED", "stderr": build.stderr[-300:]})
            continue
        got = run(WORK / "target/release/s2mut", cases)
        if got is None:
            results.append({"mutant": name, "status": "KILLED_CRASH"})
            continue
        diffs = sum((g["state"], g["fact_ids"], g.get("admission")) != e for g, e in zip(got, expected))
        status = ("BASELINE_AGREES" if diffs == 0 else "BASELINE_DISAGREES") if name == "original" else ("KILLED" if diffs else "SURVIVED")
        results.append({"mutant": name, "status": status, "differing_cases": diffs})
        print(json.dumps(results[-1]), flush=True)
    mutants = [r for r in results if r["mutant"] != "original" and r["status"] not in ("NOT_APPLICABLE", "BUILD_FAILED")]
    killed = sum(r["status"].startswith("KILLED") for r in mutants)
    write_json(TASK / "formal/MUTATION_125.json", {"created_at_utc": utc(), "oracle": "Python S2 consumer", "cases": len(cases),
                                                   "mutants_evaluated": len(mutants), "killed": killed,
                                                   "mutation_score": round(killed / len(mutants), 4) if mutants else None, "results": results})
    print(json.dumps({"killed": killed, "evaluated": len(mutants)}))


if __name__ == "__main__":
    main()
