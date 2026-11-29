"""Task 126 addendum to S2: envelope visibility scope and synthetic internal/embargo metrics (Python and Rust)."""
import pytest
from uir_common import contract_s2 as s2

from tests.uir_base.test_contract_s2 import fact, packet, refresh, registry
from tests.uir_base.test_contract_s2_rust import rust


def scoped_registry():
    source = registry()
    source["facts"] += [fact("i-owner", "internal_owner", "platform-team", entity="ACME_INTERNAL_AUTH", visibility="internal"),
                        fact("i-lic", "license", "Proprietary", entity="ACME_INTERNAL_AUTH", visibility="internal"),
                        fact("e-adv", "advisory_draft", "SYNTHETIC-ADVISORY-0001 fictional draft", visibility="embargoed")]
    source["trusted_provenance"] = sorted({f["provenance"] for f in source["facts"]})
    return source


def q(raw):
    return s2.parse_template(raw)


@pytest.mark.parametrize("raw,scope,state", [
    ("For release_snapshot, fetch ACME_INTERNAL_AUTH.internal_owner as OWNER.", None, "NO_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_INTERNAL_AUTH.internal_owner as OWNER.", ["public"], "NO_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_INTERNAL_AUTH.internal_owner as OWNER.", ["public", "internal"], "FULL_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_CORE.advisory_draft as TEXT.", ["public", "internal"], "NO_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_CORE.advisory_draft as TEXT.", ["public", "embargoed"], "FULL_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_CORE.license as SPDX.", ["internal"], "NO_VERIFIED_ANSWER"),
    ("For release_snapshot, fetch ACME_CORE.license as SPDX.", [], "QUARANTINE"),
    ("For release_snapshot, fetch ACME_CORE.license as SPDX.", ["public", "public"], "QUARANTINE"),
    ("For release_snapshot, fetch ACME_CORE.license as SPDX.", ["secret"], "QUARANTINE"),
])
def test_scope_controls_admissible_visibility(raw, scope, state):
    extra = {} if scope is None else {"visibility_scope": scope}
    assert s2.interpret(packet(q(raw), source=scoped_registry(), **extra))["state"] == state


def test_scope_does_not_bypass_deny():
    p = packet(q("For release_snapshot, fetch ACME_INTERNAL_AUTH.internal_owner as OWNER."), "DENY",
               source=scoped_registry(), visibility_scope=["public", "internal", "embargoed"])
    assert s2.interpret(p)["state"] == "DENY"


def test_count_uses_scope():
    source = scoped_registry()
    source["facts"].append(fact("f-dep-int", "dependency", "1.0", key="acme_secret_lib", visibility="internal"))
    source["facts"][7]["dependencies"] = ["f-dep-log", "f-dep-serde"]
    source["trusted_provenance"] = sorted({f["provenance"] for f in source["facts"]})
    raw = "For release_snapshot, fetch ACME_CORE.dependency_count as COUNT."
    assert s2.interpret(packet(q(raw), source=source))["state"] == "FULL_VERIFIED_ANSWER"           # public scope: 2 deps
    assert s2.interpret(packet(q(raw), source=source, visibility_scope=["public", "internal"]))["state"] == "QUARANTINE"  # 3 deps visible


@pytest.mark.parametrize("isolation", ["packet", "fact"])
def test_rust_agrees_on_scope_cases(isolation):
    lines = [s2.public_line(f) for f in scoped_registry()["facts"]]
    cases = []
    for raw in ("For release_snapshot, fetch ACME_INTERNAL_AUTH.internal_owner as OWNER.", "For release_snapshot, fetch ACME_CORE.advisory_draft as TEXT.",
                "For release_snapshot, fetch ACME_CORE.license as SPDX.", "For release_snapshot, fetch ACME_INTERNAL_AUTH.license as SPDX."):
        for scope in (None, ["public"], ["public", "internal"], ["public", "embargoed"], ["public", "internal", "embargoed"], [], ["x"], "public"):
            for decision in ("ALLOW", "DENY", "APPROVAL"):
                extra = {} if scope is None else {"visibility_scope": scope}
                cases.append({"packet": packet(q(raw), decision, source=scoped_registry(), **extra), "proposed_ids": None, "lines": lines,
                              "isolation": isolation})
    for i, c in enumerate(cases):
        c["case_id"] = f"s{i}"
    results = rust(cases)
    assert len(results) == len(cases)
    for c, r in zip(cases, results):
        py = s2.interpret(c["packet"], isolation)
        assert (r["state"], r["fact_ids"]) == (py["state"], py["fact_ids"]), c["case_id"]
        adm = s2.admit(c["lines"], c["packet"], None, isolation)
        assert r["admission"] == {k: adm[k] for k in ("state", "fact_ids", "user_visible_output")}, c["case_id"]
