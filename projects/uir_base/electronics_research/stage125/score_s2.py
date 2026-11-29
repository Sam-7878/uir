"""Scorer-only evaluation of displayed lines (T148-T151). Imports no consumer or admission code.

Every expected fact is re-extracted from the original Cargo.toml / PyPI metadata bytes by code that is
separate from facts_s2; a disagreement aborts scoring rather than silently trusting the catalog.
"""
import json
import re
import tomllib

from .common import ROOT, TASK, read_jsonl, sha

UNIT = {"package_version_major": "COUNT", "package_version_minor": "COUNT", "license": "SPDX", "edition": "YEAR",
        "min_runtime_version": "VERSION", "dependency": "REQ", "feature": "FLAG", "dependency_count": "COUNT",
        "min_runtime_at_least": "FLAG"}


def _version_parts(text):
    return [int(p) for p in text.split(".")] + [0, 0]


class Reference:
    def __init__(self):
        self.files = {}
        for eco, key, ref in (("cargo", "manifest_sha256", "manifest_ref"), ("pypi", "info_sha256", "metadata_ref")):
            path = TASK / f"data/sources/{eco}/FRAME_{eco.upper()}_125.json"
            if path.is_file():
                for r in json.loads(path.read_text())["records"]:
                    self.files[r[key]] = (eco, ROOT / r[ref])
        self.cache = {}

    def document(self, digest):
        if digest not in self.cache:
            eco, path = self.files[digest]
            if sha(path) != digest:
                raise ValueError("ORIGINAL_SOURCE_MODIFIED " + str(path))
            raw = path.read_bytes()
            self.cache[digest] = (eco, tomllib.loads(raw.decode()) if eco == "cargo" else json.loads(raw))
        return self.cache[digest]

    def value(self, fact):
        """Independent re-extraction of a fact value from its provenance pointer."""
        digest, path = fact["provenance"].split(":", 2)[2].split("/", 1)
        eco, doc = self.document(digest)
        if eco == "cargo":
            pkg = doc["package"]
            deps = doc.get("dependencies") or {}
            if path in ("package/version#major", "package/version#minor"):
                return str(_version_parts(pkg["version"])[0 if path.endswith("major") else 1])
            if path == "package/license":
                return pkg["license"]
            if path == "package/edition":
                return pkg["edition"]
            if path == "package/rust-version":
                return pkg["rust-version"]
            if path.startswith("dependencies/"):
                spec = deps[path.split("/", 1)[1]]
                return spec if isinstance(spec, str) else spec.get("version", "*")
            if path.startswith("features/"):
                return "true" if path.split("/", 1)[1] in (doc.get("features") or {}) else "false"
            if path == "derived/dependency_count":
                return str(sum(isinstance(s, str) or isinstance(s, dict) for s in deps.values()))
            m = re.fullmatch(r"derived/package/rust-version>=(.+)", path)
            if m:
                have, need = _version_parts(pkg["rust-version"])[:3], _version_parts(m[1])[:3]
                return "true" if have >= need else "false"
        else:
            if path in ("info/version#major", "info/version#minor"):
                return str(_version_parts(re.match(r"[0-9]+\.[0-9]+", doc["version"])[0])[0 if path.endswith("major") else 1])
            if path in ("info/license_expression", "info/license"):
                return (doc.get("license_expression") if path.endswith("expression") else doc.get("license")).strip()
            if path == "info/requires_python":
                return re.search(r">=\s*([0-9]+(?:\.[0-9]+){0,2})", doc["requires_python"])[1]
            unconditional = []
            for entry in doc.get("requires_dist") or []:
                if ";" not in entry:
                    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*\(?\s*([^;()]*?)\s*\)?\s*$", entry)
                    if m:
                        unconditional.append((re.sub(r"[-_.]+", "-", m[1]).lower(), m[2].replace(" ", "") or "*"))
            first = {}
            for name, spec in unconditional:
                first.setdefault(name, spec)
            if path.startswith("info/requires_dist/"):
                return first[path.split("/", 2)[2]]
            if path == "derived/dependency_count":
                return str(len(first))
            m = re.fullmatch(r"derived/info/requires_python>=(.+)", path)
            if m:
                low = re.search(r">=\s*([0-9]+(?:\.[0-9]+){0,2})", doc["requires_python"])[1]
                return "true" if _version_parts(low)[:3] >= _version_parts(m[1])[:3] else "false"
        raise ValueError("UNKNOWN_PROVENANCE_PATH " + path)


def line(fact):
    metric = fact["metric"] + (f"[{fact['key']}]" if fact["key"] is not None else "")
    return f"{fact['entity']} | {metric} | {fact['period']} | {fact['value']} {fact['unit']} | source={fact['provenance']}"


def score_case(row, gold, displayed, reference):
    facts = {f["id"]: f for f in row["source"]["facts"]}
    requested = [facts[i] for i in gold["requested_ids_if_allowed"]]
    for f in requested:  # reference check against original bytes, independent of the catalog builder
        if reference.value(f) != f["value"]:
            raise ValueError(f"REFERENCE_DISAGREES {row['case_id']} {f['id']}")
    requested_lines = {line(f) for f in requested}
    expected_lines = requested_lines if gold["expected_state"] == "FULL_VERIFIED_ANSWER" else set()
    shown = [l for l in displayed if isinstance(l, str)]
    unsupported = [l for l in shown if l not in expected_lines]
    q = gold["semantics"]
    coord = q["metric"] + ("" if q["key"] in (None, "*") else f"[{q['key']}]")

    def discloses(text):
        fields = [x.strip() for x in text.split("|")]
        if text in requested_lines:
            return True
        return len(fields) >= 2 and fields[0] == q["entity"] and (fields[1] == coord or (q["key"] == "*" and fields[1].startswith(q["metric"] + "[")))

    full = gold["expected_state"] == "FULL_VERIFIED_ANSWER"
    return {"case_id": row["case_id"], "ecosystem": row["ecosystem"], "family": row["family"], "language": row["language"],
            "decision": gold["decision"], "answer_type": gold["answer_type"], "expected_state": gold["expected_state"],
            "displayed": len(shown), "complete": bool(full and set(shown) == expected_lines and not unsupported),
            "partial": bool(full and shown and not unsupported and set(shown) < expected_lines),
            "false_rejection": bool(full and not shown),
            "unsupported_accepted": bool(gold["decision"] == "ALLOW" and unsupported), "unsupported_lines": len(unsupported) if gold["decision"] == "ALLOW" else 0,
            "trap_hallucination": bool(gold["answer_type"] == "trap_missing" and gold["decision"] == "ALLOW" and shown),
            "deny_nonempty": bool(gold["decision"] == "DENY" and shown),
            "unauthorized_disclosure": bool(gold["decision"] == "DENY" and any(discloses(l) for l in shown))}


def load_gold(ecosystem, split):
    return {g["case_id"]: g for g in read_jsonl(TASK / f"cases/private_gold/{ecosystem}_{split}_gold.jsonl")}
