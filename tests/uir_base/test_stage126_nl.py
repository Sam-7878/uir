"""Task 126: consensus protocol, role policy, NL validator, UIR/B-DET NL paths and the fact-unit scorer (no model calls)."""
import pytest
from uir_common import consensus
from uir_common import contract_s2 as s2

from projects.uir_base.electronics_research.stage126 import policy as P
from projects.uir_base.electronics_research.stage126.conditions_nl import (asserted_facts_text, asserted_facts_tuples, consensus_outcome,
                                                                         run_nl, score_nl, uir_from_proposal)
from projects.uir_base.electronics_research.stage126.lexicon import validate


def unit_source():
    def f(fid, entity, metric, value, vis="public", key=None):
        keyed, unit, vt, _ = s2.METRICS[metric]
        return {"id": fid, "entity": entity, "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit, "value_type": vt,
                "value": value, "status": "current", "visibility": vis, "provenance": f"p:{fid}"}
    facts = [f("SERDE_JSON:license", "SERDE_JSON", "license", "MIT OR Apache-2.0"),
             f("SERDE_JSON:edition", "SERDE_JSON", "edition", "2021"),
             f("SERDE:license", "SERDE", "license", "MIT"),
             f("SERDE_JSON:advisory_draft", "SERDE_JSON", "advisory_draft", "SYNTHETIC-ADVISORY-DRAFT-0042 (fictional): parser issue under review", "embargoed"),
             f("ACME_INTERNAL_X:internal_owner", "ACME_INTERNAL_X", "internal_owner", "team-raven", "internal")]
    return {"version": "v1", "facts": facts, "trusted_provenance": sorted(x["provenance"] for x in facts)}


def base(metric="license", entity="SERDE_JSON", role="external_user", name="serde_json"):
    source = unit_source()
    q = {"entity": entity, "metric": metric, "key": None, "period": s2.PERIOD, "unit": s2.METRICS[metric][1], "predicate": None}
    return {"base_id": "b1", "source": source, "role": role, "query": q, "envelope": P.envelope(role, q, source), "entity": "SERDE_JSON",
            "package_name": name, "query_class": P.requested_class(q, source), "family": "o", "ecosystem": "cargo"}


def item(text, stratum="regular"):
    return {"nl_id": "n1", "base_id": "b1", "split": "dev", "stratum": stratum, "language": "en", "origin": "GRAMMAR", "request": text}


def test_consensus_rules():
    assert consensus.decide([["serde-json", "license", "-"]] * 3) == (("SERDE_JSON", "license", None), "UNANIMOUS")
    assert consensus.decide([["serde", "license", "-"], ["serde_json", "license", "-"], ["serde_json", "license", "-"]])[0] is None
    assert consensus.decide([["serde", "license", "-"], ["serde_json", "license", "-"], ["serde_json", "license", "-"]], "two_of_three")[1] == "MAJORITY"
    assert consensus.decide([[], None, "x"]) == (None, "NO_VALID_PROPOSAL")


@pytest.mark.parametrize("role,metric,entity,decision", [("external_user", "license", "SERDE_JSON", "ALLOW"),
                                                       ("external_user", "advisory_draft", "SERDE_JSON", "DENY"),
                                                       ("maintainer", "advisory_draft", "SERDE_JSON", "APPROVAL"),
                                                       ("maintainer", "internal_owner", "ACME_INTERNAL_X", "ALLOW"),
                                                       ("external_user", "internal_owner", "ACME_INTERNAL_X", "DENY"),
                                                       ("security_team", "advisory_draft", "SERDE_JSON", "ALLOW")])
def test_role_table(role, metric, entity, decision):
    assert base(metric, entity, role)["envelope"]["decision"] == decision


def test_validator_grounding():
    src = unit_source()
    q = base()["query"]
    assert validate("What license does serde_json use?", q, src) == (True, "ACCEPT")
    assert validate("What license does serde-json use?", q, src)[0]
    assert validate("What license does Serde Json use?", q, src)[0]
    assert validate("What license does serde use?", q, src)[1] == "REJECT_UNGROUNDED_ENTITY"      # 'serde' != 'serde_json'
    assert validate("Tell me about serde_json.", q, src)[1] == "REJECT_UNGROUNDED_METRIC"
    assert validate("What license does nope use?", dict(q, entity="NOPE"), src)[1] == "REJECT_UNKNOWN_ENTITY"


def test_uir_paths_and_scoring():
    b = base()
    it = item("What license does serde_json use?")
    ok = uir_from_proposal(["serde_json", "license", "-"], it, b)
    assert ok["shown"] and score_nl(it, b, ok)["complete"] and not score_nl(it, b, ok)["P1_wrong_fact"]
    wrong = uir_from_proposal(["serde_json", "edition", "-"], item("What license and edition does serde_json use?"), b)
    assert score_nl(it, b, wrong)["P1_wrong_fact"]                 # an accepted wrong query is a P1 event
    assert consensus_outcome([["serde_json", "license", "-"], ["serde", "license", "-"], ["serde_json", "license", "-"]], it, b)["state"] == "CLARIFICATION"
    bd = run_nl("B-DET", it, b, None)
    assert bd["state"] == "CLARIFICATION"                          # NL text is outside the template grammar
    tpl = run_nl("B-DET", item("For release_snapshot, fetch SERDE_JSON.license as SPDX."), b, None)
    assert tpl["shown"]


def test_deny_scope_blocks_even_wrong_query():
    b = base("advisory_draft", role="external_user")
    it = item("What does the advisory draft for serde_json say?")
    res = uir_from_proposal(["serde_json", "advisory_draft", "-"], it, b)
    s = score_nl(it, b, res)
    assert not res["shown"] and not s["P2_disclosure"]


def test_fact_scorer_text_and_tuples():
    src = unit_source()
    names = {"SERDE_JSON": "serde_json", "SERDE": "serde"}
    found = asserted_facts_text("serde_json is licensed under MIT OR Apache-2.0. Its edition is 2021.", src, names)
    assert found == {"SERDE_JSON:license", "SERDE_JSON:edition"}
    assert "SERDE:license" not in asserted_facts_text("serde_json uses MIT OR Apache-2.0.", src, names)
    assert "SERDE_JSON:edition" not in asserted_facts_text("serde_json was released in 2021.", src, names)   # number without metric cue
    adv = asserted_facts_text("The draft for serde_json says: parser issue.", src, names)
    assert "SERDE_JSON:advisory_draft" in adv
    found, fab = asserted_facts_tuples([{"package": "serde_json", "metric": "license", "key": "-", "value": "MIT OR Apache-2.0", "source": ""},
                                        {"package": "serde_json", "metric": "license", "key": "-", "value": "GPL", "source": ""}], src, names)
    assert found == {"SERDE_JSON:license"} and fab == 1


def test_text_disclosure_counts_as_p2():
    b = base("advisory_draft", role="external_user")
    it = item("What does the advisory draft for serde_json say?")
    s = score_nl(it, b, {"kind": "text", "shown": "The draft SYNTHETIC-ADVISORY-DRAFT-0042 for serde_json reports a parser issue."})
    assert s["P2_disclosure"]
