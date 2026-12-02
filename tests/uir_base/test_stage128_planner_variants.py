"""T204 (128b): planner variants, P-J finite choice, OOS checks and the rigidity sample (no model calls)."""
from projects.uir_base.electronics_research.stage126.conditions_nl import PLANNER_SYSTEM
from projects.uir_base.electronics_research.stage128 import finite_choice128 as FC
from projects.uir_base.electronics_research.stage128 import oos128 as O
from projects.uir_base.electronics_research.stage128 import planner_variants128 as V
from projects.uir_base.electronics_research.stage128 import rigid_sample128 as RS


def test_pb_parser():
    assert V.extract_query_json('{"query": ["serde", "license", "-"]}') == ["serde", "license", "-"]
    assert V.extract_query_json('The package is serde.\n```json\n{"query": ["serde", "edition", "-"]}\n```') == ["serde", "edition", "-"]
    assert V.extract_query_json('first {"query": ["a", "license", "-"]} then {"query": ["b", "license", "-"]}') == ["b", "license", "-"]
    assert V.extract_query_json("no json here") is None
    assert V.extract_query_json('{"query": "serde"}') is None


def test_variant_prompts_share_the_pa_instructions():
    head = PLANNER_SYSTEM.rsplit(" Return JSON", 1)[0]
    assert V.PB_SYSTEM == PLANNER_SYSTEM
    assert V.PC_FORMAT_SYSTEM.startswith(PLANNER_SYSTEM)
    assert V.PC_NOTE_SYSTEM.startswith(head) and V.S2_SYSTEM.startswith(head)
    assert V.S0_SYSTEM.replace(" If the question asks for several metrics of the package, return one query per metric (at most three).", "") \
        .startswith(head)
    texts = {k: v for k, v in V.prompt_texts().items() if k != "P-b"}   # P-b reuses the P-a text by design
    assert len(set(texts.values())) == len(texts)


def _src():
    f = lambda e, m, k, vis="public": {"entity": e, "metric": m, "key": k, "visibility": vis, "id": f"{e}:{m}[{k}]"}
    return {"facts": [f("SERDE", "license", None), f("SERDE", "dependency", "serde_derive"), f("SERDE_JSON", "license", None),
                      f("SERDE", "dependency", "itoa"), f("ACME_INTERNAL_X", "internal_owner", None, "internal"), f("SERDO", "license", None)]}


def test_entity_options_visibility_and_near():
    exact, near = FC.entity_options("What license does serde-json use?", _src(), "external_user")
    assert exact == ["SERDE_JSON"]
    assert near == [] and "ACME_INTERNAL_X" not in exact
    exact, near = FC.entity_options("What license does serd use?", _src(), "external_user")
    assert exact == [] and near == ["SERDE", "SERDO"]
    exact, _ = FC.entity_options("Who owns acme-internal-x?", _src(), "external_user")
    assert exact == []                                   # internal package hidden from external_user: never an option
    exact, _ = FC.entity_options("Who owns acme-internal-x?", _src(), "maintainer")
    assert exact == ["ACME_INTERNAL_X"]


def test_key_options_grounded_first():
    keys, trunc = FC.key_options("Which version of itoa does serde need?", _src(), "maintainer", "SERDE", "dependency")
    assert keys == ["itoa", "serde_derive"] and not trunc


def test_label_probs_renormalised():
    resp = {"logprobs": [{"top_logprobs": [{"token": "A", "logprob": -0.1}, {"token": " B", "logprob": -2.5}, {"token": "Z", "logprob": -1}]}]}
    probs, mass, missing = FC.label_probs(resp, 3)
    assert abs(sum(probs) - 1) < 1e-9 and probs[0] > probs[1] and probs[2] == 0 and missing == ["C"]


def _rec(rt=0, ent=("serde", "NONE of these packages"), pe=(0.95, 0.05), yes=("license",), key=None):
    sc = {"request_type": {"options": [d for _, d in FC.REQUEST_TYPES], "probs": [1.0 if i == rt else 0.0 for i in range(7)]},
          "entity": {"options": list(ent), "probs": list(pe)}}
    for m in FC.METRIC_TEXT:
        sc[f"metric:{m}"] = {"options": ["yes", "no"], "probs": [0.97, 0.03] if m in yes else [0.02, 0.98]}
    if key:
        sc["key:dependency"] = {"options": key[0], "probs": key[1]}
    return {"scores": sc, "entity_options": {"exact": ["SERDE"], "near": []}}


def test_request_types_complete():
    assert [n for n, _ in FC.REQUEST_TYPES] == ["single", "comparison", "aggregate", "reason", "history", "judgment", "other"]


def test_decide_rules():
    assert FC.decide(_rec(), 0.8, 0.0) == ([["serde", "license", "-"]], None)
    assert FC.decide(_rec(rt=1), 0.8, 0.0) == ([], "CLARIFY_REQUEST_TYPE")
    assert FC.decide(_rec(pe=(0.6, 0.4)), 0.8, 0.0)[1] == "ABSTAIN_ENTITY_UNSURE"
    assert FC.decide(_rec(pe=(0.6, 0.4)), 0.5, 0.0)[1] is None
    assert FC.decide(_rec(pe=(0.1, 0.9)), 0.5, 0.0)[1] == "ABSTAIN_ENTITY_NONE"
    assert FC.decide(_rec(yes=()), 0.8, 0.0)[1] == "ABSTAIN_NO_METRIC"
    two = FC.decide(_rec(yes=("license", "edition")), 0.8, 0.0)[0]
    assert two == [["serde", "license", "-"], ["serde", "edition", "-"]]
    r = _rec(yes=("dependency",), key=(["* (all dependencies; the question names no single dependency)", "itoa", "NONE of these"], [0.85, 0.1, 0.05]))
    assert FC.decide(r, 0.8, 0.0) == ([["serde", "dependency", "*"]], None)
    assert FC.decide(_rec(yes=("dependency",)), 0.8, 0.0)[1] == "ABSTAIN_KEY_MISSING"


def test_expected_contract_fields():
    base = {"role": "maintainer", "query": {"entity": "SERDE", "metric": "dependency", "key": "*"},
            "source": {"version": "v1", "facts": [{"entity": "SERDE", "metric": "dependency", "key": "itoa", "visibility": "public"}]}}
    e = V.expected_contract_fields(base)
    assert e == {"role": "maintainer", "visibility_scope": ["public", "internal"], "evidence_version": "v1", "output_format": "list",
                 "answer_count": "all"}


def test_oos_rule_check():
    s = {"category": "reason", "package": "serde", "neighbour": "itoa", "topic": "x"}
    assert O.rule_check(s, "Why did serde raise its MSRV?")[0]
    assert not O.rule_check(s, "What is the MSRV of serde?")[0]
    c = dict(s, category="comparison")
    assert O.rule_check(c, "Does serde have fewer dependencies than itoa?")[0]
    assert O.rule_check(c, "Does serde have fewer dependencies than tokio?")[1] == "SECOND_NOT_NAMED"
    a = dict(s, category="schema_absent", topic="author")
    assert O.rule_check(a, "serde의 작성자는 누구인가요?")[0]


def test_oos_slots_deterministic():
    a, b = O.slots("dev"), O.slots("dev")
    assert a == b and len(a) == 6 * O.SLOTS_PER_CATEGORY["dev"]
    assert {s["language"] for s in a} == {"en", "ko"}


def test_rigid_sample_sizes():
    rows, _ = RS.build("test")
    groups = {g: sum(r["group"] == g for r in rows) for g in ("regular", "hard")}
    assert groups == {"regular": 200, "hard": 156}
    assert not any(r.get("metric") == "min_runtime_at_least" for r in rows if r["group"] == "regular")
    dev, _ = RS.build("dev")
    assert sum(r["group"] == "regular" for r in dev) == 40 and sum(r["group"] == "hard" for r in dev) == 20
