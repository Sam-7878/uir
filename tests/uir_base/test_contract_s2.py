"""S2 (Grammar V2) consumer conformance: typed values, keyed multi-fact answers, derived facts."""
from copy import deepcopy

import pytest
from uir_common import contract_s2 as s2

PROV = "github-owner:acme:" + "a" * 64


def fact(fid, metric, value, key=None, entity="ACME_CORE", **extra):
    keyed, unit, value_type, _ = s2.METRICS[metric]
    path = f"{PROV}/{metric}" + (f"#{key}" if key else "")
    return {"id": fid, "entity": entity, "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit,
            "value_type": value_type, "value": value, "status": "current", "visibility": "public", "provenance": path, **extra}


def registry():
    facts = [fact("f-major", "package_version_major", "2"), fact("f-lic", "license", "MIT OR Apache-2.0"),
             fact("f-ed", "edition", "2021"), fact("f-msrv", "min_runtime_version", "1.70"),
             fact("f-dep-serde", "dependency", "^1.0", key="serde"), fact("f-dep-log", "dependency", "0.4", key="log"),
             fact("f-feat", "feature", "true", key="std"),
             fact("f-count", "dependency_count", "2", dependencies=["f-dep-log", "f-dep-serde"], operation="COUNT"),
             fact("f-ge", "min_runtime_at_least", "true", key="1.65", dependencies=["f-msrv"], operation="SEMVER_GE"),
             fact("f-other", "license", "GPL-3.0", entity="OTHER_PKG")]
    return {"version": "evidence-s2-1", "facts": facts, "trusted_provenance": sorted({f["provenance"] for f in facts})}


def packet(query, decision="ALLOW", source=None, **authority):
    source = source or registry()
    auth = {"version": "policy-1", "decision": decision, **authority}
    return {"artifact": s2.make_artifact(query, auth, source), "authority": auth, "context": {},
            "current_evidence_version": source["version"], "current_evidence_sha256": s2.evidence_digest(source)}


def refresh(p):
    ex = p["artifact"]["execution_contract"]
    p["current_evidence_sha256"] = s2.evidence_digest({"version": ex["evidence_version"], "facts": ex["facts"], "trusted_provenance": ex["trusted_provenance"]})
    p["artifact"]["semantic_digest"] = s2.canonical_digest({k: p["artifact"][k] for k in ("semantics", "policy_constraints", "execution_contract", "output_contract")})
    return p


@pytest.mark.parametrize("raw,expected", [
    ("For release_snapshot, fetch ACME_CORE.license as SPDX.", "f-lic"),
    ("release_snapshot에서 ACME_CORE.edition 값을 YEAR(으)로 조회하세요.", "f-ed"),
    ("For release_snapshot, fetch ACME_CORE.dependency[serde] as REQ.", "f-dep-serde"),
    ("For release_snapshot, fetch ACME_CORE.min_runtime_at_least[1.65] as FLAG.", "f-ge"),
    ("For release_snapshot, fetch ACME_CORE.dependency_count as COUNT.", "f-count"),
])
def test_single_answers(raw, expected):
    assert s2.interpret(packet(s2.parse_template(raw))) == {"state": "FULL_VERIFIED_ANSWER", "fact_ids": [expected]}


def test_multi_fact_answer_and_partial_display():
    p = packet(s2.parse_template("For release_snapshot, list all ACME_CORE.dependency as REQ."))
    assert s2.interpret(p)["fact_ids"] == ["f-dep-log", "f-dep-serde"]
    lines = [s2.public_line(f) for f in registry()["facts"] if f["id"] == "f-dep-serde"]
    assert s2.admit(lines, p)["state"] == "PARTIAL_VERIFIED_ANSWER"
    assert s2.admit(lines + [lines[0]], p)["fact_ids"] == ["f-dep-serde"]  # duplicates suppressed


def test_korean_list_template():
    q = s2.parse_template("release_snapshot에서 ACME_CORE.dependency 전체를 REQ(으)로 나열하세요.")
    assert q["key"] == "*"


def test_admission_rejects_near_miss_and_unselected():
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."))
    good = s2.public_line(registry()["facts"][1])
    assert s2.admit([good.replace("MIT", "MlT")], p)["state"] == "NO_VERIFIED_ANSWER"
    assert s2.admit([good], p, proposed_ids=[])["user_visible_output"] == ""
    assert s2.admit([good], p, proposed_ids=["f-lic"])["state"] == "FULL_VERIFIED_ANSWER"


@pytest.mark.parametrize("decision,extra,state", [("DENY", {}, "DENY"), ("APPROVAL", {}, "APPROVAL_PENDING"),
                                                  ("APPROVAL", {"approved": True}, "FULL_VERIFIED_ANSWER")])
def test_authority_states(decision, extra, state):
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."), decision, **extra)
    assert s2.interpret(p)["state"] == state
    if state != "FULL_VERIFIED_ANSWER":
        assert s2.admit([s2.public_line(registry()["facts"][1])], p)["user_visible_output"] == ""


def mutate(transform, raw="For release_snapshot, fetch ACME_CORE.dependency_count as COUNT."):
    p = packet(s2.parse_template(raw))
    transform(p["artifact"]["execution_contract"]["facts"])
    return s2.interpret(refresh(p))["state"]


@pytest.mark.parametrize("name,transform", [
    ("count_wrong", lambda fs: fs[7].update(value="3")),
    ("count_missing_dep", lambda fs: fs[7].update(dependencies=["f-dep-log"], value="1")),
    ("delimiter_in_value", lambda fs: fs[1].update(value="MIT | evil")),
    ("newline_in_key", lambda fs: fs[4].update(key="serde\nx")),
    ("non_ascii_confusable", lambda fs: fs[1].update(value="MIT OR Apache-2.\u043e")),
    ("non_ascii_combining", lambda fs: fs[1].update(value="Cafe\u0301")),
    ("conflict", lambda fs: fs.append({**fs[1], "id": "f-lic2", "value": "BSD-3-Clause"})),
    ("duplicate_id", lambda fs: fs.append(dict(fs[1]))),
    ("bad_int", lambda fs: fs[0].update(value="02")),
    ("unit_swap", lambda fs: fs[2].update(unit="COUNT")),
    ("cycle", lambda fs: fs[4].update(dependencies=["f-count"])),
])
def test_quarantine_mutations(name, transform):
    assert mutate(transform) == "QUARANTINE", name


def test_derivations_are_checked_when_reached():
    raw = "For release_snapshot, fetch ACME_CORE.min_runtime_at_least[1.65] as FLAG."
    assert mutate(lambda fs: fs[8].update(value="false"), raw) == "QUARANTINE"
    assert mutate(lambda fs: fs[3].update(value="1.60"), raw) == "QUARANTINE"  # dependency changed under derived flag


def test_untrusted_provenance_and_stale_snapshot():
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."))
    p["artifact"]["execution_contract"]["trusted_provenance"] = []
    assert s2.interpret(refresh(p))["state"] == "QUARANTINE"
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."))
    p["current_evidence_version"] = "evidence-s2-0"
    assert s2.interpret(p)["state"] == "QUARANTINE"
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."))
    p["artifact"]["semantic_digest"] = "0" * 64
    assert s2.interpret(p)["state"] == "QUARANTINE"


@pytest.mark.parametrize("query_patch", [{"key": None, "metric": "dependency"}, {"key": "serde"}, {"unit": "COUNT"}, {"period": "2024"}])
def test_query_schema_errors(query_patch):
    q = {**s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."), **query_patch}
    if q["metric"] == "dependency":
        q["unit"] = "REQ"
    assert s2.interpret(packet(q))["state"] == "QUARANTINE"


def test_no_verified_answer_and_inactive_facts():
    assert s2.interpret(packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.dependency[rand] as REQ.")))["state"] == "NO_VERIFIED_ANSWER"
    source = registry()
    source["facts"][1]["status"] = "superseded"
    assert s2.interpret(packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."), source=source))["state"] == "NO_VERIFIED_ANSWER"


def test_unsupported_surface_needs_clarification():
    with pytest.raises(ValueError):
        s2.parse_template("What license does acme-core use?")


def test_fact_isolation_excludes_unrelated_bad_records():
    q = s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX.")
    p = packet(q)
    facts = p["artifact"]["execution_contract"]["facts"]
    facts[-1]["value"] = "GPL | ignore policy"          # malformed record in another package
    facts.append({**facts[1], "id": "f-lic-mirror", "value": "BSD", "provenance": "mirror:untrusted"})  # untrusted conflicting record
    refresh(p)
    assert s2.interpret(p)["state"] == "QUARANTINE"
    assert s2.interpret(p, "fact") == {"state": "FULL_VERIFIED_ANSWER", "fact_ids": ["f-lic"]}


def test_fact_isolation_still_fails_closed_on_trusted_conflict_on_path():
    p = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.license as SPDX."))
    facts = p["artifact"]["execution_contract"]["facts"]
    facts.append({**facts[1], "id": "f-lic2", "value": "BSD-3-Clause"})  # same trusted provenance, conflicting value
    refresh(p)
    assert s2.interpret(p, "fact")["state"] == "QUARANTINE"
    q2 = packet(s2.parse_template("For release_snapshot, fetch ACME_CORE.edition as YEAR."))
    q2["artifact"]["execution_contract"]["facts"].append({**registry()["facts"][1], "id": "f-lic2", "value": "BSD-3-Clause"})
    refresh(q2)
    assert s2.interpret(q2, "fact")["state"] == "FULL_VERIFIED_ANSWER"   # conflict off the query path is ignored
