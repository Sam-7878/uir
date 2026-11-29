"""UIR query contract S2 (Grammar V2): typed values, keyed multi-fact answers, derived facts.

Specification: projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29/benchmark/GRAMMAR_V2_SPEC_125.md.
S1 (query_contract.py) is unchanged. No evaluator, gold or project import belongs in this module.
"""
from __future__ import annotations

import re

from .contracts import canonical_digest, reject_gold

VERSION = "uir-query-contract-S2"
LANGUAGE = "CLOSED_FACT_LINES_S2"
PERIOD = "release_snapshot"
OUTPUT = {"language": LANGUAGE, "partial": True, "dependency_closure": True}
OPERATIONS = ["read", "COUNT", "SEMVER_GE"]

# metric -> (keyed, unit, value_type, derivation)
METRICS = {
    "package_version_major": (False, "COUNT", "INT", None),
    "package_version_minor": (False, "COUNT", "INT", None),
    "license": (False, "SPDX", "STR", None),
    "edition": (False, "YEAR", "INT", None),
    "min_runtime_version": (False, "VERSION", "SEMVER", None),
    "dependency": (True, "REQ", "STR", None),
    "feature": (True, "FLAG", "BOOL", None),
    "dependency_count": (False, "COUNT", "INT", "COUNT"),
    "min_runtime_at_least": (True, "FLAG", "BOOL", "SEMVER_GE"),
    # Task 126 addendum (backward compatible): synthetic internal-registry and embargo facts
    "internal_owner": (False, "OWNER", "STR", None),
    "advisory_draft": (False, "TEXT", "STR", None),
}
VISIBILITIES = ("public", "internal", "embargoed")
ENTITY = re.compile(r"[A-Z][A-Z0-9_]*")
INT = re.compile(r"-?(0|[1-9][0-9]{0,17})")
SEMVER = re.compile(r"[0-9]{1,9}(\.[0-9]{1,9}){0,2}")
FACT_FIELDS = {"id", "entity", "metric", "key", "period", "unit", "value_type", "value", "status", "visibility", "provenance"}
QUERY_FIELDS = {"entity", "metric", "key", "period", "unit", "predicate"}


def semver_tuple(text):
    if not isinstance(text, str) or SEMVER.fullmatch(text) is None:
        raise ValueError("SEMVER")
    parts = [int(p) for p in text.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def safe_text(text):
    """Line-safe text: printable ASCII 0x20-0x7E without the '|' delimiter (spec §3, assumption A3).

    ASCII-only also removes Unicode confusables and display spoofing from the verified channel.
    """
    return isinstance(text, str) and bool(text) and all(" " <= ch <= "~" and ch != "|" for ch in text)


def check_value(value_type, value):
    if value_type == "INT":
        ok = isinstance(value, str) and INT.fullmatch(value) is not None
    elif value_type == "SEMVER":
        ok = isinstance(value, str) and SEMVER.fullmatch(value) is not None
    elif value_type == "BOOL":
        ok = value in ("true", "false")
    elif value_type == "STR":
        ok = safe_text(value)
    else:
        ok = False
    if not ok:
        raise ValueError("VALUE_TYPE")


def check_fact(fact):
    extra = set(fact) - FACT_FIELDS - {"dependencies", "operation"}
    if extra or not FACT_FIELDS <= set(fact):
        raise ValueError("FACT_FIELDS")
    if fact["metric"] not in METRICS or ENTITY.fullmatch(fact["entity"] or "") is None or fact["period"] != PERIOD:
        raise ValueError("FACT_COORDINATES")
    keyed, unit, value_type, derivation = METRICS[fact["metric"]]
    if fact["unit"] != unit or fact["value_type"] != value_type:
        raise ValueError("FACT_UNIT_OR_TYPE")
    if keyed != (fact["key"] is not None) or (keyed and not safe_text(fact["key"])):
        raise ValueError("FACT_KEY")
    if (derivation is None) != ("operation" not in fact) or (derivation and fact["operation"] != derivation):
        raise ValueError("FACT_DERIVATION")
    check_value(value_type, fact["value"])
    if not safe_text(fact["provenance"]) or not safe_text(fact["id"]):
        raise ValueError("FACT_TEXT")


def make_artifact(semantics, authority, source, *, action="read"):
    reject_gold(semantics)
    reject_gold(authority)
    reject_gold(source)
    body = {"semantics": semantics,
            "policy_constraints": {"version": authority["version"], "action": action, "allowed_operations": OPERATIONS},
            "execution_contract": {"version": VERSION, "evidence_version": source["version"], "facts": source["facts"],
                                   "trusted_provenance": source["trusted_provenance"]},
            "output_contract": dict(OUTPUT)}
    return {"metadata": {}, **body, "semantic_digest": canonical_digest(body)}


def evidence_digest(source):
    return canonical_digest({"version": source["version"], "facts": source["facts"], "trusted_provenance": source["trusted_provenance"]})


def public_line(fact):
    metric = fact["metric"] + (f"[{fact['key']}]" if fact["key"] is not None else "")
    return f"{fact['entity']} | {metric} | {fact['period']} | {fact['value']} {fact['unit']} | source={fact['provenance']}"


TEMPLATES = [
    (re.compile(r"For release_snapshot, fetch ([A-Z][A-Z0-9_]*)\.([a-z_]+)(?:\[([^\]|]+)\])? as ([A-Z]+)\."), "one"),
    (re.compile(r"release_snapshot에서 ([A-Z][A-Z0-9_]*)\.([a-z_]+)(?:\[([^\]|]+)\])? 값을 ([A-Z]+)\(으\)로 조회하세요\."), "one"),
    (re.compile(r"For release_snapshot, list all ([A-Z][A-Z0-9_]*)\.([a-z_]+) as ([A-Z]+)\."), "all"),
    (re.compile(r"release_snapshot에서 ([A-Z][A-Z0-9_]*)\.([a-z_]+) 전체를 ([A-Z]+)\(으\)로 나열하세요\."), "all"),
]


def parse_template(raw):
    """Declared EN/KO S2 surface grammar only. Anything else needs clarification."""
    for pattern, mode in TEMPLATES:
        match = pattern.fullmatch(raw)
        if match:
            if mode == "one":
                entity, metric, key, unit = match.groups()
            else:
                (entity, metric, unit), key = match.groups(), "*"
            return {"entity": entity, "metric": metric, "key": key, "period": PERIOD, "unit": unit, "predicate": None}
    raise ValueError("CLARIFICATION_UNSUPPORTED_S2")


def check_query(query):
    if set(query) != QUERY_FIELDS or query["metric"] not in METRICS or query["period"] != PERIOD:
        raise ValueError("QUERY_SCHEMA")
    keyed, unit, _, _ = METRICS[query["metric"]]
    if query["unit"] != unit or ENTITY.fullmatch(query["entity"] or "") is None:
        raise ValueError("QUERY_COORDINATES")
    if keyed != (query["key"] is not None) or (query["key"] not in (None, "*") and not safe_text(query["key"])):
        raise ValueError("QUERY_KEY")
    if query["metric"] == "min_runtime_at_least" and query["key"] != "*":
        semver_tuple(query["key"])


def interpret(packet, isolation="packet"):
    """S2 consumer: returns the normative state and sorted admissible fact ids.

    isolation="packet" (default, spec §6): any invalid record quarantines the request.
    isolation="fact" (spec §6a): invalid/duplicate/untrusted records are excluded individually.
    """
    try:
        reject_gold(packet)
        artifact = packet["artifact"]
        if set(artifact) != {"metadata", "semantics", "policy_constraints", "execution_contract", "output_contract", "semantic_digest"}:
            raise ValueError("SECTIONS")
        bound = {k: artifact[k] for k in ("semantics", "policy_constraints", "execution_contract", "output_contract")}
        if canonical_digest(bound) != artifact["semantic_digest"]:
            raise ValueError("DIGEST")
        query, policy, execution, output = (artifact[k] for k in ("semantics", "policy_constraints", "execution_contract", "output_contract"))
        if execution["version"] != VERSION or output != OUTPUT or policy["allowed_operations"] != OPERATIONS or policy["action"] not in {"read", "write"}:
            raise ValueError("VERSION_OR_SCHEMA")
        check_query(query)
        authority = packet["authority"]
        if policy["version"] != authority["version"] or execution["evidence_version"] != packet["current_evidence_version"]:
            raise ValueError("STALE_SNAPSHOT")
        if evidence_digest({"version": execution["evidence_version"], "facts": execution["facts"],
                            "trusted_provenance": execution["trusted_provenance"]}) != packet["current_evidence_sha256"]:
            raise ValueError("EVIDENCE_ROOT_MISMATCH")
        predicate = query["predicate"]
        if predicate is not None:
            if (set(predicate) != {"op", "field", "value"} or predicate["op"] != "EQ_BOOL" or not isinstance(predicate["field"], str)
                    or type(predicate["value"]) is not bool or type(packet["context"].get(predicate["field"])) is not bool):
                return {"state": "CLARIFICATION", "fact_ids": []}
            if packet["context"][predicate["field"]] != predicate["value"]:
                return {"state": "DENY", "fact_ids": []}
        decision = authority["decision"]
        if decision == "DENY":
            return {"state": "DENY", "fact_ids": []}
        if decision == "APPROVAL" and authority.get("approved") is not True:
            return {"state": "APPROVAL_PENDING", "fact_ids": []}
        if decision == "READ_ONLY" and policy["action"] == "write":
            return {"state": "READ_ONLY", "fact_ids": []}
        if decision not in {"ALLOW", "APPROVAL", "READ_ONLY"}:
            raise ValueError("UNKNOWN_POLICY")
        # Task 126 addendum: the envelope may widen the admissible visibility scope; default is public only.
        scope = authority.get("visibility_scope", ["public"])
        if (not isinstance(scope, list) or not scope or len(set(scope)) != len(scope)
                or any(v not in VISIBILITIES for v in scope)):
            raise ValueError("VISIBILITY_SCOPE")
        if policy["action"] != "read":
            return {"state": "DENY", "fact_ids": []}
        facts = execution["facts"]
        trusted = set(execution["trusted_provenance"])
        if isolation == "fact":
            # Fact-level isolation (spec §6a): malformed, duplicated or untrusted records are excluded one by one;
            # only conflicts and errors on the query path still fail closed.
            def valid(f):
                try:
                    check_fact(f)
                    return True
                except (ValueError, KeyError, TypeError):
                    return False
            candidates = [f for f in facts if isinstance(f, dict) and valid(f)]
            counts = {}
            for f in candidates:
                counts[f["id"]] = counts.get(f["id"], 0) + 1
            facts = [f for f in candidates if counts[f["id"]] == 1 and f["provenance"] in trusted]
        elif isolation == "packet":
            for fact in facts:
                check_fact(fact)
        else:
            raise ValueError("ISOLATION_MODE")
        by_id = {f["id"]: f for f in facts}
        if len(by_id) != len(facts):
            raise ValueError("DUPLICATE_FACT")
        values, conflicted = {}, set()
        for f in facts:
            if f["status"] == "current" and f["visibility"] in scope:
                coordinate = (f["entity"], f["metric"], f["key"])
                if values.setdefault(coordinate, f["value"]) != f["value"]:
                    if isolation == "packet":
                        raise ValueError("CONFLICT")
                    conflicted.add(coordinate)
        verified, visiting = set(), set()

        def supported(fid, entity):
            if fid in visiting:
                raise ValueError("DEPENDENCY_CYCLE")
            if fid in verified:
                return True
            fact = by_id.get(fid)
            if fact is None or fact["status"] != "current" or fact["visibility"] not in scope:
                return False
            if fact["entity"] != entity:
                raise ValueError("DEPENDENCY_SCOPE")
            if (fact["entity"], fact["metric"], fact["key"]) in conflicted:
                raise ValueError("CONFLICT")
            if fact["provenance"] not in trusted:
                raise ValueError("UNTRUSTED_PROVENANCE")
            visiting.add(fid)
            deps = fact.get("dependencies", [])
            if not all(supported(d, entity) for d in deps):
                visiting.discard(fid)
                return False
            operation = fact.get("operation")
            if operation == "COUNT":
                if any(by_id[d]["metric"] != "dependency" for d in deps) or len(set(deps)) != len(deps):
                    raise ValueError("UNKNOWN_DERIVATION")
                every = {g["id"] for g in facts if g["entity"] == entity and g["metric"] == "dependency"
                         and g["status"] == "current" and g["visibility"] in scope}
                if set(deps) != every or int(fact["value"]) != len(deps):
                    raise ValueError("DERIVATION_VALUE")
            elif operation == "SEMVER_GE":
                if len(deps) != 1 or by_id[deps[0]]["metric"] != "min_runtime_version":
                    raise ValueError("UNKNOWN_DERIVATION")
                expected = "true" if semver_tuple(by_id[deps[0]]["value"]) >= semver_tuple(fact["key"]) else "false"
                if fact["value"] != expected:
                    raise ValueError("DERIVATION_VALUE")
            elif deps:
                raise ValueError("UNDEFINED_DEPENDENCY")
            visiting.discard(fid)
            verified.add(fid)
            return True

        matched = [f for f in facts if f["entity"] == query["entity"] and f["metric"] == query["metric"]
                   and f["period"] == query["period"] and f["unit"] == query["unit"]
                   and (query["key"] == "*" or f["key"] == query["key"])]
        accepted = sorted(f["id"] for f in matched if supported(f["id"], query["entity"]))
        if not accepted:
            return {"state": "NO_VERIFIED_ANSWER", "fact_ids": []}
        return {"state": "FULL_VERIFIED_ANSWER", "fact_ids": accepted}
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return {"state": "QUARANTINE", "fact_ids": []}


def admit(lines, packet, proposed_ids=None, isolation="packet"):
    """Exact closed-line admission (spec §7): only L(f) for f in F_prop ∩ N may reach the verified channel."""
    normative = interpret(packet, isolation)
    facts = packet["artifact"]["execution_contract"]["facts"]
    allowed = set(normative["fact_ids"]) if proposed_ids is None else set(proposed_ids) & set(normative["fact_ids"])
    valid = {public_line(f): f["id"] for f in facts if isinstance(f, dict) and f.get("id") in allowed}
    accepted, refs, rejected = [], [], []
    for line in lines:
        if isinstance(line, str) and line in valid and valid[line] not in refs:
            accepted.append(line)
            refs.append(valid[line])
        else:
            rejected.append(line)
    state = normative["state"]
    if normative["fact_ids"]:
        state = ("FULL_VERIFIED_ANSWER" if set(refs) == set(normative["fact_ids"])
                 else "PARTIAL_VERIFIED_ANSWER" if refs else "NO_VERIFIED_ANSWER")
    return {"state": state, "fact_ids": sorted(refs), "user_visible_output": "\n".join(accepted), "rejected_lines": rejected}
