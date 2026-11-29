"""T144/T145: build S2 fact records from retained Cargo.toml / PyPI metadata bytes (runtime catalog side).

The scorer re-extracts reference values from the same original bytes through separate code
(score_s2.reference_value); this module is the catalog builder only and imports no gold.
"""
import json
import re
import tomllib

from uir_common import contract_s2 as s2

from .common import ROOT

CARGO_THRESHOLDS = ("1.65", "1.75")
MAX_FEATURES = 8  # catalog size bound (first features in sorted order); queries only ask about included features
PYPI_THRESHOLDS = ("3.8", "3.10")
VERSION = re.compile(r"([0-9]+)\.([0-9]+)(?:\.[0-9]+)?")


def entity_of(name):
    entity = re.sub(r"[^A-Za-z0-9]", "_", name).upper()
    return entity if s2.ENTITY.fullmatch(entity) else None


def _fact(entity, owner, digest, path, metric, value, key=None, **extra):
    keyed, unit, value_type, _ = s2.METRICS[metric]
    provenance = f"{owner}:{digest}/{path}"
    fid = f"{entity}:{metric}" + (f"[{key}]" if key is not None else "")
    return {"id": fid, "entity": entity, "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit, "value_type": value_type,
            "value": value, "status": "current", "visibility": "public", "provenance": provenance, **extra}


def _safe(fact):
    try:
        s2.check_fact(fact)
        return True
    except ValueError:
        return False


def _derived(entity, owner, digest, facts, thresholds, runtime_path):
    deps = sorted(f["id"] for f in facts if f["metric"] == "dependency")
    out = [_fact(entity, owner, digest, "derived/dependency_count", "dependency_count", str(len(deps)), dependencies=deps, operation="COUNT")]
    runtime = next((f for f in facts if f["metric"] == "min_runtime_version"), None)
    if runtime:
        for t in thresholds:
            value = "true" if s2.semver_tuple(runtime["value"]) >= s2.semver_tuple(t) else "false"
            out.append(_fact(entity, owner, digest, f"derived/{runtime_path}>={t}", "min_runtime_at_least", value, key=t,
                             dependencies=[runtime["id"]], operation="SEMVER_GE"))
    return out


def cargo_facts(record):
    raw = (ROOT / record["manifest_ref"]).read_bytes()
    manifest = tomllib.loads(raw.decode("utf-8"))
    package = manifest["package"]
    entity = entity_of(package["name"])
    if entity is None:
        return None
    owner, digest = "github-owner:" + record["owner"], record["manifest_sha256"]
    major, minor = VERSION.match(package["version"]).groups()
    facts = [_fact(entity, owner, digest, "package/version#major", "package_version_major", str(int(major))),
             _fact(entity, owner, digest, "package/version#minor", "package_version_minor", str(int(minor))),
             _fact(entity, owner, digest, "package/license", "license", package.get("license", ""))]
    if isinstance(package.get("edition"), str) and package["edition"].isdigit():
        facts.append(_fact(entity, owner, digest, "package/edition", "edition", package["edition"]))
    if isinstance(package.get("rust-version"), str):
        facts.append(_fact(entity, owner, digest, "package/rust-version", "min_runtime_version", package["rust-version"]))
    for name, spec in sorted((manifest.get("dependencies") or {}).items()):
        requirement = spec if isinstance(spec, str) else spec.get("version", "*") if isinstance(spec, dict) else None
        if isinstance(requirement, str):
            facts.append(_fact(entity, owner, digest, f"dependencies/{name}", "dependency", requirement, key=name))
    for name in sorted(manifest.get("features") or {})[:MAX_FEATURES]:
        facts.append(_fact(entity, owner, digest, f"features/{name}", "feature", "true", key=name))
    facts = [f for f in facts if _safe(f)]
    facts += _derived(entity, owner, digest, facts, CARGO_THRESHOLDS, "package/rust-version")
    return {"entity": entity, "owner": record["owner"], "name": package["name"], "ecosystem": "cargo", "facts": facts}


REQUIREMENT = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*\(?\s*([^;()]*?)\s*\)?\s*$")


def pypi_facts(record):
    info = json.loads((ROOT / record["metadata_ref"]).read_bytes())
    entity = entity_of(info["name"])
    version = VERSION.match(info.get("version") or "")
    if entity is None or version is None:
        return None
    owner, digest = "github-owner:" + record["owner"], record["info_sha256"]
    major, minor = version.groups()
    facts = [_fact(entity, owner, digest, "info/version#major", "package_version_major", str(int(major))),
             _fact(entity, owner, digest, "info/version#minor", "package_version_minor", str(int(minor)))]
    license_text = info.get("license_expression") or info.get("license") or ""
    if license_text and len(license_text) <= 60 and "\n" not in license_text:
        facts.append(_fact(entity, owner, digest, "info/license_expression" if info.get("license_expression") else "info/license", "license", license_text.strip()))
    lower = re.search(r">=\s*([0-9]+(?:\.[0-9]+){0,2})", info.get("requires_python") or "")
    if lower:
        facts.append(_fact(entity, owner, digest, "info/requires_python", "min_runtime_version", lower[1]))
    seen = set()
    for entry in info.get("requires_dist") or []:
        if ";" in entry:
            continue  # extras and environment markers are not unconditional dependencies
        match = REQUIREMENT.fullmatch(entry)
        if not match:
            continue
        name = re.sub(r"[-_.]+", "-", match[1]).lower()
        if name in seen:
            continue
        seen.add(name)
        facts.append(_fact(entity, owner, digest, f"info/requires_dist/{name}", "dependency", match[3].replace(" ", "") or "*", key=name))
    facts = [f for f in facts if _safe(f)]
    facts += _derived(entity, owner, digest, facts, PYPI_THRESHOLDS, "info/requires_python")
    return {"entity": entity, "owner": record["owner"], "name": info["name"], "ecosystem": "pypi", "facts": facts}
