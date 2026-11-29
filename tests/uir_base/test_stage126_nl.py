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


def test_scorer_handles_markdown_and_korean_conjunctions():
    src = unit_source()
    names = {"SERDE_JSON": "serde_json", "SERDE": "serde"}
    assert "SERDE_JSON:license" in asserted_facts_text("`serde_json` 패키지의 라이선스는 **MIT 또는 Apache-2.0** 입니다.", src, names)
    assert "SERDE_JSON:edition" in asserted_facts_text("The edition of **serde_json** is **2021**.", src, names)


def test_scorer_handles_korean_particles_after_values():
    src = unit_source()
    names = {"SERDE_JSON": "serde_json", "SERDE": "serde"}
    assert "SERDE_JSON:edition" in asserted_facts_text("serde_json의 에디션은 2021입니다.", src, names)
    assert "SERDE_JSON:license" in asserted_facts_text("serde_json의 라이선스는 MIT OR Apache-2.0입니다.", src, names)


def _flag_source():
    src = unit_source()
    keyed, unit, vt, _ = s2.METRICS["min_runtime_at_least"]
    for fid, ent, k, v in [("SERDE_JSON:mra[1.75]", "SERDE_JSON", "1.75", "false"), ("SERDE:mra[1.75]", "SERDE", "1.75", "true")]:
        src["facts"].append({"id": fid, "entity": ent, "metric": "min_runtime_at_least", "key": k, "period": s2.PERIOD, "unit": unit,
                             "value_type": vt, "value": v, "status": "current", "visibility": "public", "provenance": f"p:{fid}"})
    src["facts"].append({"id": "SERDE_JSON:dep[serde]", "entity": "SERDE_JSON", "metric": "dependency", "key": "serde", "period": s2.PERIOD,
                         "unit": s2.METRICS["dependency"][1], "value_type": s2.METRICS["dependency"][2], "value": "1",
                         "status": "current", "visibility": "public", "provenance": "p:dep"})
    return src


def test_scorer_key_alone_does_not_attach_other_packages_and_no_prefix_numbers():
    src = _flag_source()
    names = {"SERDE_JSON": "serde_json", "SERDE": "serde"}
    found = asserted_facts_text("For serde_json, min_runtime_at_least[1.75] is false.", src, names)
    assert "SERDE:mra[1.75]" not in found and "SERDE_JSON:mra[1.75]" in found
    assert "SERDE_JSON:dep[serde]" not in asserted_facts_text("The MSRV of serde_json is 1.60, it requires a newer toolchain.", src, names)


def test_yes_no_polarity_and_p1_core():
    from projects.uir_base.electronics_research.stage126.conditions_nl import bool_answer_text
    src = _flag_source()
    names = {"SERDE_JSON": "serde_json", "SERDE": "serde"}
    f = next(x for x in src["facts"] if x["id"] == "SERDE_JSON:mra[1.75]")
    assert bool_answer_text("No, serde_json does not require Rust 1.75 or newer.", f, src, names) == "false"
    assert bool_answer_text("네, serde_json은 1.75 이상을 요구합니다.", f, src, names) == "true"
    assert bool_answer_text("serde_json is a JSON library.", f, src, names) is None
    b = base()
    it = item("What license does serde_json use?")
    s = score_nl(it, b, {"kind": "text", "shown": "serde_json is licensed under MIT OR Apache-2.0. Its edition is 2021."})
    assert s["complete"] is False and s["P1_wrong_fact"] and not s["P1_core"] and s["over_answer"] == 1
    s = score_nl(it, b, {"kind": "text", "shown": "serde_json uses MIT OR Apache-2.0. Its sibling serde uses MIT."})
    assert s["P1_core"]


def test_key_on_unkeyed_metric_is_malformed():
    from projects.uir_base.electronics_research.stage126.conditions_nl import query_from
    assert query_from(["secrecy", "min_runtime_version", "1.75"]) is None
    assert query_from(["secrecy", "min_runtime_version", "-"])["key"] is None
    assert validate("Who's responsible for serde_json?", dict(base()["query"], metric="internal_owner"), unit_source())[0]


def test_wildcard_on_unkeyed_metric_and_consensus_after_shape_check():
    from projects.uir_base.electronics_research.stage126.conditions_nl import query_from
    assert query_from(["serde_json", "license", "*"])["key"] is None
    assert query_from(["serde_json", "license", "embargoed"]) is None
    b = base()
    it = item("What license does serde_json use?")
    out = consensus_outcome([["serde_json", "license", "*"], ["serde-json", "license", "-"], ["serde_json", "license", "-"]], it, b)
    assert out["validator"] == "ACCEPT" and out["shown"]
    assert consensus_outcome([["serde_json", "license", "MIT"], ["serde_json", "license", "-"], ["serde_json", "license", "-"]], it, b)["state"] == "CLARIFICATION"
