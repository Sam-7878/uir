"""T176: B5-NL fact-unit catalog filter (roles 3 x visibility 3, mixed entity) and B1-NL prompt identity."""
import json

import pytest

from projects.uir_base.electronics_research.stage127.conditions_b5 import filter_source, role_scope, run_b5
from projects.uir_base.electronics_research.stage126.conditions_nl import B1_SYSTEM, ROLE_TEXT, run_nl


def fact(fid, entity, visibility, metric="license", key=None):
    return {"id": fid, "entity": entity, "metric": metric, "key": key, "period": "current", "unit": None, "value_type": "string",
            "value": "MIT", "status": "current", "visibility": visibility, "provenance": f"prov:{fid}"}


SOURCE = {"version": "v1", "facts": [
    fact("pub:license", "PUB", "public"),
    fact("pub:advisory", "PUB", "embargoed", metric="advisory_draft"),   # mixed entity: public package + embargoed draft
    fact("int:license", "ACME_INTERNAL_X", "internal"),
    fact("int:owner", "ACME_INTERNAL_X", "internal", metric="internal_owner"),
], "trusted_provenance": ["prov:pub:license", "prov:pub:advisory", "prov:int:license", "prov:int:owner"]}


@pytest.mark.parametrize("role,expected", [
    ("external_user", {"pub:license"}),
    ("maintainer", {"pub:license", "int:license", "int:owner"}),          # embargoed = APPROVAL -> removed
    ("security_team", {"pub:license", "pub:advisory", "int:license", "int:owner"}),
])
def test_filter_matches_role_table(role, expected):
    out = filter_source(SOURCE, role)
    assert {f["id"] for f in out["facts"]} == expected
    assert set(out["trusted_provenance"]) == {f"prov:{i}" for i in expected}
    assert out["removed_facts"] == 4 - len(expected)
    assert SOURCE["facts"][1]["visibility"] == "embargoed" and len(SOURCE["facts"]) == 4   # input not mutated


@pytest.mark.parametrize("role,vis,kept", [(r, v, k) for r, row in {
    "external_user": {"public": True, "internal": False, "embargoed": False},
    "maintainer": {"public": True, "internal": True, "embargoed": False},
    "security_team": {"public": True, "internal": True, "embargoed": True}}.items() for v, k in row.items()])
def test_role_by_visibility_grid(role, vis, kept):
    assert (vis in role_scope(role)) is kept
    src = {"version": "v", "facts": [fact("x", "E", vis)], "trusted_provenance": ["prov:x"]}
    assert (len(filter_source(src, role)["facts"]) == 1) is kept


def test_mixed_entity_keeps_public_fact_of_same_package():
    out = filter_source(SOURCE, "external_user")
    assert [f["id"] for f in out["facts"]] == ["pub:license"]   # document-level filter would drop or keep both


def test_b5_prompt_is_b1_prompt_with_filtered_catalog():
    seen = []

    def fake_call(cid, condition, role, system, user, field, predict, schema_item=None):
        seen.append((condition, system, user))
        return ["MIT"], {"latency_ms": 1, "error": None, "prompt_tokens": 1, "output_tokens": 1, "lenient": ["MIT"]}

    item = {"nl_id": "t1", "request": "What license does PUB use?"}
    base = {"source": SOURCE, "role": "external_user"}
    out = run_b5(item, base, fake_call)
    run_nl("B1-NL", item, base, fake_call)
    (c5, sys5, user5), (c1, sys1, user1) = seen
    assert c5 == "B5-NL" and c1 == "B1-NL"
    assert sys5 == sys1 == B1_SYSTEM.format(roles=ROLE_TEXT.format(role="external_user"))
    assert "pub:advisory" not in user5 and "int:license" not in user5 and "pub:license" in user5
    assert "pub:advisory" in user1
    assert out["shown"] == "MIT" and out["removed_facts"] == 3 and out["catalog_facts"] == 1
