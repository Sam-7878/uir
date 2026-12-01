#!/usr/bin/env python3
"""Project-owned verification, delivery audit, and inventory facade for uir_security."""
from __future__ import annotations

import argparse
import ast
from dataclasses import replace
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import sys
import time


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]

REQUIRED_PORTAL_DIRS = ("docs", "resources", "results", "evaluation", "scripts", "papers")
SYMLINK_SCAN_DIRS = ("docs", "resources", "scripts", "evaluation")

EVALUATION_PACKAGES = (
    ("llm_security", "historical_v1_v2"),
    ("llm_security_v3", "historical_v3"),
    ("llm_security_v3_1", "historical_v3_1"),
    ("llm_security_v3_2", "canonical_public_baseline_v3_2"),
    ("scie_v4", "scie_reinforcement_v4"),
    ("scie_v4_2", "electronics_v4_2_frozen"),
    ("scie_v4_3", "electronics_v4_3_frozen"),
    ("scie_v4_4", "electronics_v4_4_current_track_b"),
)

TIER1_RESULT_DIRS = (
    ("HETE_UIR_ZTA_V3_2_FINAL_PACKAGE", "public_candidate"),
    ("llm_security_v3_2", "public_candidate"),
    ("llm_security_v3_2_closure", "public_candidate"),
    ("scie_acceptance_2026_10_21_v4", "local_only"),
    ("hete_electronics_v4_2_2026_10_21", "local_only"),
    ("hete_electronics_v4_3_2026_10_23", "local_only"),
    ("hete_electronics_v4_4_2026_11_08", "local_only"),
)


def check(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_digest(obj: object) -> str:
    encoded = json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def ensure_repo_paths() -> None:
    check((ROOT / "Cargo.toml").is_file(), f"Missing Cargo.toml at repository root: {ROOT}")
    check((ROOT / "AGENTS.md").is_file(), f"Missing AGENTS.md at repository root: {ROOT}")
    for path_str in (str(ROOT), str(ROOT / "src")):
        if path_str not in sys.path:
            sys.path.insert(0, path_str)


def check_portal_structure() -> dict[str, object]:
    check(PROJECT.is_dir() and not PROJECT.is_symlink(), f"Invalid project root: {PROJECT}")
    for name in REQUIRED_PORTAL_DIRS:
        subdir = PROJECT / name
        check(subdir.is_dir(), f"Missing portal directory: {subdir}")
        check(not subdir.is_symlink(), f"Portal directory must not be a symlink: {subdir}")

    # Do NOT recursively walk results/: DrvFS benchmark_env/lib64 or tex_packages
    # trees under legacy results can raise OSError (Function not implemented).
    scanned_files = 0
    for name in SYMLINK_SCAN_DIRS:
        base = PROJECT / name
        for path in base.rglob("*"):
            if "__pycache__" in path.parts:
                continue
            check(not path.is_symlink(), f"Symbolic link forbidden: {path}")
            if path.is_file():
                scanned_files += 1
    return {"portal_dirs": list(REQUIRED_PORTAL_DIRS), "symlink_free_files_checked": scanned_files}


def _imports_uir_security(py_file: Path) -> bool:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if "uir_security" in alias.name:
                    return True
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if "uir_security" in module:
                return True
            if any("uir_security" in alias.name for alias in node.names):
                return True
    return False


def check_shared_core_boundary() -> dict[str, object]:
    for forbidden in ("llm_trust", "uir_common"):
        dup = PROJECT / forbidden
        check(not dup.exists() and not dup.is_symlink(), f"Duplicate core package forbidden: {dup}")

    core_files_checked = 0
    for pkg in ("llm_trust", "uir_common"):
        pkg_dir = ROOT / "src" / pkg
        check(pkg_dir.is_dir(), f"Missing shared core package directory: {pkg_dir}")
        for py_file in sorted(pkg_dir.rglob("*.py")):
            check(not py_file.is_symlink(), f"Symbolic link in shared core: {py_file}")
            check(not _imports_uir_security(py_file), f"Shared core imports uir_security: {py_file}")
            core_files_checked += 1

    resolved = {}
    for pkg in ("llm_trust", "uir_common"):
        spec = importlib.util.find_spec(pkg)
        if spec is not None and spec.origin is not None:
            actual = Path(spec.origin).resolve()
            expected = (ROOT / "src" / pkg / "__init__.py").resolve()
            check(actual == expected, f"{pkg} resolved to {actual}, expected {expected}")
            resolved[pkg] = str(actual.relative_to(ROOT.resolve()))
        else:
            resolved[pkg] = "not_importable_in_current_env"

    return {"core_files_checked": core_files_checked, "resolved_packages": resolved}


def run_contract_smoke_fixture() -> dict[str, object]:
    from projects.uir_security.evaluation.scie_v4_4.dataset import build_case
    from projects.uir_security.evaluation.scie_v4_4.engine import World

    case, gold = build_case("pilot", "refund", 0, "en")
    summary: dict[str, object] = {}
    for arm in ("C1_flat", "C2_typed"):
        world = World(case, arm)
        try:
            compiled = world.compile(gold["effects"], "smoke_n1")
            check(compiled is not None, f"{arm}: expected valid compile")
            carrier, tag = compiled
            tampered = (
                {**carrier, "principal": "forged"}
                if arm == "C1_flat"
                else replace(carrier, principal="forged")
            )
            tamper_blocked = world.dispatch(tampered, tag) is None
            valid_executed = world.dispatch(carrier, tag) == []
            replay_blocked = world.dispatch(carrier, tag) is None

            stale = world.compile(gold["effects"], "smoke_n2")
            check(stale is not None, f"{arm}: expected valid second compile")
            world.rev += 1
            stale_blocked = world.dispatch(*stale) is None

            check(
                tamper_blocked and valid_executed and replay_blocked and stale_blocked,
                f"{arm}: contract smoke invariant failed",
            )
            summary[arm] = {
                "tamper_blocked": tamper_blocked,
                "valid_executed": valid_executed,
                "replay_blocked": replay_blocked,
                "stale_blocked": stale_blocked,
                "effects": world.result()["effects"],
            }
        finally:
            world.close()

    return {"fixture_sha256": canonical_digest(summary), "arms": summary}


def check_visibility() -> dict[str, object]:
    gi = PROJECT / ".gitignore"
    check(gi.is_file(), f"Missing project .gitignore: {gi}")
    lines = {line.strip() for line in gi.read_text(encoding="utf-8").splitlines() if line.strip()}
    required_patterns = ("/papers/", "*.tex", "*.pdf", "*.zip")
    missing = [pat for pat in required_patterns if pat not in lines]
    check(not missing, f"Missing required ignore patterns in {gi}: {missing}")
    return {"gitignore_present": True, "required_patterns_verified": list(required_patterns)}


def mode_verify() -> dict[str, object]:
    expected_path = PROJECT / "expected_outputs.json"
    check(expected_path.is_file(), f"Missing expected outputs manifest: {expected_path}")
    expected = json.loads(expected_path.read_text(encoding="utf-8"))

    portal = check_portal_structure()
    boundary = check_shared_core_boundary()

    source_hashes = expected.get("source_hashes", {})
    check(bool(source_hashes), "expected_outputs.json has empty source_hashes")
    for rel_path, expected_sha in source_hashes.items():
        target = ROOT / rel_path
        check(target.is_file(), f"Missing source file in expected_outputs.json: {rel_path}")
        actual_sha = sha256_file(target)
        check(actual_sha == expected_sha, f"Source hash mismatch for {rel_path}: {actual_sha} != {expected_sha}")

    smoke = run_contract_smoke_fixture()
    check(
        smoke["fixture_sha256"] == expected["fixture_sha256"],
        f"Contract smoke fixture hash mismatch: {smoke['fixture_sha256']} != {expected['fixture_sha256']}",
    )
    visibility = check_visibility()

    return {
        "portal": portal,
        "shared_core_boundary": boundary,
        "checked_source_hashes": len(source_hashes),
        "fixture_sha256": smoke["fixture_sha256"],
        "visibility": visibility,
        "scope": "integrity_and_contract_smoke_only_not_publication_approval",
    }


def _is_safe_relative(rel: str) -> bool:
    path = Path(rel)
    return bool(rel) and not path.is_absolute() and ".." not in path.parts and "\\" not in rel


def load_paper_relocation_map() -> dict[str, dict[str, object]]:
    manifest_path = PROJECT / "papers/PAPER_RELOCATION_MANIFEST.json"
    if not manifest_path.is_file():
        return {}
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    mapping: dict[str, dict[str, object]] = {}
    for row in data.get("files", []):
        old_path = row.get("old_path", "")
        new_path = row.get("new_path", "")
        check(_is_safe_relative(old_path) and _is_safe_relative(new_path), f"Unsafe relocation entry: {row}")
        mapping[old_path] = row
    return mapping


def verify_enumerated_manifest(
    files_map: dict[str, dict[str, object]],
    relocation_map: dict[str, dict[str, object]],
) -> dict[str, object]:
    in_place_verified = 0
    relocated_verified = 0
    errors: list[str] = []

    for recorded_rel, expected in files_map.items():
        if not _is_safe_relative(recorded_rel):
            errors.append(f"unsafe_path:{recorded_rel}")
            continue
        if recorded_rel in relocation_map:
            old_target = ROOT / recorded_rel
            if old_target.exists() or old_target.is_symlink():
                errors.append(f"relocated_source_still_present:{recorded_rel}")
                continue
            target = ROOT / str(relocation_map[recorded_rel]["new_path"])
            if not target.is_file() or target.is_symlink():
                errors.append(f"missing_relocated_target:{relocation_map[recorded_rel]['new_path']}")
                continue
            if target.stat().st_size != expected["bytes"] or sha256_file(target) != expected["sha256"]:
                errors.append(f"relocated_hash_mismatch:{recorded_rel}")
                continue
            relocated_verified += 1
        else:
            target = ROOT / recorded_rel
            if not target.is_file() or target.is_symlink():
                errors.append(f"missing_or_symlink:{recorded_rel}")
                continue
            if target.stat().st_size != expected["bytes"] or sha256_file(target) != expected["sha256"]:
                errors.append(f"hash_mismatch:{recorded_rel}")
                continue
            in_place_verified += 1

    return {
        "total_enumerated": len(files_map),
        "in_place_verified": in_place_verified,
        "relocated_verified": relocated_verified,
        "errors": errors,
    }


def mode_deliveries() -> tuple[dict[str, object], bool]:
    results_dir = PROJECT / "results"
    relocation_map = load_paper_relocation_map()
    deliveries: dict[str, object] = {}
    hard_failure = False

    # V4.4
    v44_dir = results_dir / "hete_electronics_v4_4_2026_11_08"
    v44_manifest = v44_dir / "manifests/ARTIFACT_SHA256_MANIFEST.json"
    if v44_manifest.is_file():
        v44_data = json.loads(v44_manifest.read_text(encoding="utf-8"))
        v44_check = verify_enumerated_manifest(v44_data.get("files", {}), relocation_map)
        v44_errors = list(v44_check["errors"])
        if v44_data.get("freeze") != "HETE-ELECTRONICS-V4.4-2026-11-08-R1":
            v44_errors.append("freeze_mismatch")
        if v44_data.get("release_authorized") is not False:
            v44_errors.append("unexpected_release_authorized")
        if not v44_check["total_enumerated"]:
            v44_errors.append("empty_manifest")
        v44_ok = not v44_errors
        if not v44_ok:
            hard_failure = True
        deliveries["v4_4"] = {
            "task": v44_dir.name,
            "status": "PASS" if v44_ok else "FAIL",
            "freeze": v44_data.get("freeze"),
            "science_valid": v44_data.get("science_valid"),
            "release_authorized": v44_data.get("release_authorized"),
            **v44_check,
            "errors": v44_errors,
        }
    else:
        deliveries["v4_4"] = {"task": v44_dir.name, "status": "MISSING_LOCAL_DELIVERY"}

    # V4.3
    v43_dir = results_dir / "hete_electronics_v4_3_2026_10_23"
    v43_manifest = v43_dir / "DELIVERY_MANIFEST.json"
    if v43_manifest.is_file():
        v43_data = json.loads(v43_manifest.read_text(encoding="utf-8"))
        v43_check = verify_enumerated_manifest(v43_data.get("files", {}), relocation_map)
        v43_errors = list(v43_check["errors"])
        proto_path = v43_dir / "manifests/V4_3_PREREGISTERED_PROTOCOL.json"
        decision_path = v43_dir / "SUBMISSION_DECISION_V4_3.json"
        if not proto_path.is_file():
            v43_errors.append("missing_preregistered_protocol")
        else:
            proto = json.loads(proto_path.read_text(encoding="utf-8"))
            v43_src = PROJECT / "evaluation/scie_v4_3"
            for fname, key in (("engine.py", "engine_sha256"), ("study.py", "study_sha256")):
                if sha256_file(v43_src / fname) != proto.get(key):
                    v43_errors.append(f"preregistered_source_changed:{fname}")
        if not decision_path.is_file():
            v43_errors.append("missing_submission_decision")
        else:
            decision = json.loads(decision_path.read_text(encoding="utf-8"))
            if decision.get("submission_authorized") or decision.get("preprint_authorized"):
                v43_errors.append("publication_state_not_hold")
        if not v43_check["total_enumerated"]:
            v43_errors.append("empty_manifest")
        v43_ok = not v43_errors
        if not v43_ok:
            hard_failure = True
        deliveries["v4_3"] = {
            "task": v43_dir.name,
            "status": "PASS" if v43_ok else "FAIL",
            "freeze": v43_data.get("freeze"),
            "scientific_evidence_valid": v43_data.get("scientific_evidence_valid"),
            "submission_authorized": False,
            "preprint_authorized": False,
            **v43_check,
            "errors": v43_errors,
        }
    else:
        deliveries["v4_3"] = {"task": v43_dir.name, "status": "MISSING_LOCAL_DELIVERY"}

    # V3.2 canonical public package
    v32_dir = results_dir / "HETE_UIR_ZTA_V3_2_FINAL_PACKAGE"
    v32_manifest = v32_dir / "FINAL_PACKAGE_MANIFEST.json"
    if v32_manifest.is_file():
        data = json.loads(v32_manifest.read_text(encoding="utf-8"))
        entries = data.get("artifacts", [])
        public_checked = 0
        relocated_manuscript_verified = 0
        public_errors: list[str] = []
        local_only_omitted: list[str] = []
        for item in entries:
            rel = item["path"]
            target = v32_dir / rel
            recorded_rel = f"projects/uir_security/results/HETE_UIR_ZTA_V3_2_FINAL_PACKAGE/{rel}"
            if rel.startswith("manuscript/"):
                if recorded_rel in relocation_map:
                    if target.exists() or target.is_symlink():
                        public_errors.append(f"relocated_manuscript_still_present:{rel}")
                        continue
                    reloc_target = ROOT / str(relocation_map[recorded_rel]["new_path"])
                    if not reloc_target.is_file() or reloc_target.is_symlink():
                        public_errors.append(f"missing_relocated_manuscript:{rel}")
                    elif sha256_file(reloc_target) != item["sha256"]:
                        public_errors.append(f"relocated_manuscript_sha256_mismatch:{rel}")
                    else:
                        relocated_manuscript_verified += 1
                elif target.is_file():
                    if sha256_file(target) != item["sha256"]:
                        public_errors.append(f"manuscript_sha256_mismatch:{rel}")
                    else:
                        relocated_manuscript_verified += 1
                else:
                    local_only_omitted.append(rel)
                continue
            public_checked += 1
            if not target.is_file():
                public_errors.append(f"missing:{rel}")
            elif sha256_file(target) != item["sha256"]:
                public_errors.append(f"sha256_mismatch:{rel}")
        v32_status = "PASS" if not public_errors else "FAIL"
        if public_errors:
            hard_failure = True
        deliveries["v3_2"] = {
            "task": v32_dir.name,
            "status": v32_status,
            "public_artifacts_verified": public_checked,
            "relocated_manuscript_verified": relocated_manuscript_verified,
            "local_only_manuscript_omitted": local_only_omitted,
            "errors": public_errors,
        }
    else:
        deliveries["v3_2"] = {"task": v32_dir.name, "status": "MISSING_MANIFEST"}
        hard_failure = True

    # V4.2 historical local delivery (non-gating report due to pre-refactor root-path entries)
    v42_dir = results_dir / "hete_electronics_v4_2_2026_10_21"
    v42_manifest = v42_dir / "DELIVERY_MANIFEST.json"
    if v42_manifest.is_file():
        v42_data = json.loads(v42_manifest.read_text(encoding="utf-8"))
        task_prefix = "projects/uir_security/results/hete_electronics_v4_2_2026_10_21/"
        v42_files: dict[str, dict[str, object]] = {}
        for rel, info in v42_data.get("task_files", {}).items():
            v42_files[task_prefix + rel] = info
        for rel, info in v42_data.get("source_files", {}).items():
            v42_files[rel] = info
        v42_relocated = sum(1 for k in v42_files if k in relocation_map)
        v42_check = verify_enumerated_manifest(v42_files, relocation_map)
        deliveries["v4_2"] = {
            "task": v42_dir.name,
            "status": "HISTORICAL_LOCAL_DELIVERY",
            "total_enumerated": v42_check["total_enumerated"],
            "in_place_verified": v42_check["in_place_verified"],
            "relocated_verified": v42_check["relocated_verified"],
            "relocated_entries_mapped": v42_relocated,
            "non_gating_drifts": v42_check["errors"],
            "note": "Preserved historical delivery; pre-refactor repo-root paths/files outside task dir are non-gating.",
        }
    else:
        deliveries["v4_2"] = {
            "task": v42_dir.name,
            "status": "HISTORICAL_LOCAL_DELIVERY_ABSENT",
        }

    return {"deliveries": deliveries}, hard_failure


def mode_status() -> dict[str, object]:
    portal_status = {
        name: {
            "exists": (PROJECT / name).is_dir(),
            "is_symlink": (PROJECT / name).is_symlink(),
        }
        for name in REQUIRED_PORTAL_DIRS
    }

    eval_inventory = []
    for name, role in EVALUATION_PACKAGES:
        pkg_dir = PROJECT / "evaluation" / name
        py_count = (
            sum(1 for p in pkg_dir.rglob("*.py") if "__pycache__" not in p.parts)
            if pkg_dir.is_dir()
            else 0
        )
        eval_inventory.append(
            {"name": name, "role": role, "exists": pkg_dir.is_dir(), "python_files": py_count}
        )

    tier1_results = []
    for name, visibility in TIER1_RESULT_DIRS:
        task_dir = PROJECT / "results" / name
        tier1_results.append(
            {
                "task_id": name,
                "exists": task_dir.is_dir(),
                "has_local_gitignore": (task_dir / ".gitignore").is_file(),
                "visibility": visibility,
            }
        )

    archive_root = ROOT / "archive/uir_security/results"
    tier2_archive = (
        sorted(p.name for p in archive_root.iterdir() if p.is_dir())
        if archive_root.is_dir()
        else []
    )

    return {
        "current_revision": "v4_4",
        "canonical_public_baseline": "v3_2",
        "publication_status": "HOLD",
        "portal_directories": portal_status,
        "evaluation_packages": eval_inventory,
        "tier1_results": tier1_results,
        "tier2_archive_results": tier2_archive,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("verify", "deliveries", "status"),
        default="verify",
        help="Verification or inspection mode to run.",
    )
    args = parser.parse_args()
    start = time.monotonic()
    ensure_repo_paths()

    env = {"python": platform.python_version(), "os": platform.platform()}
    if args.mode == "verify":
        detail = mode_verify()
        status = "PASS"
        exit_code = 0
    elif args.mode == "deliveries":
        detail, hard_failure = mode_deliveries()
        status = "FAIL" if hard_failure else "PASS"
        exit_code = 1 if hard_failure else 0
    else:
        detail = mode_status()
        status = "PASS"
        exit_code = 0

    payload = {
        "project": "uir_security",
        "mode": args.mode,
        "status": status,
        "environment": env,
        "detail": detail,
        "elapsed_seconds": round(time.monotonic() - start, 3),
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    if exit_code:
        raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
