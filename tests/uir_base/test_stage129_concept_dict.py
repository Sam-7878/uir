"""T208-7: alias dictionary DICT_129 and the concept validator (no model calls)."""
import yaml

from projects.uir_base.electronics_research.stage126.lexicon import METRIC_CUES, name_variants, validate as validate126
from projects.uir_base.electronics_research.stage129 import concept_validator as CV
from projects.uir_base.electronics_research.stage129.common129 import TASK, TASK126, read_jsonl

D = yaml.safe_load(open(TASK / "resources/DICT_129.yaml", encoding="utf-8"))
FAKE = {"leaf": {"license": ["license"], "edition": ["edition"]}, "parent_of": {"license": "P.METADATA", "edition": "P.VERSION"},
        "parents": {"P.METADATA": {"terms": ["metadata"], "children": ["license", "feature"]},
                    "P.VERSION": {"terms": ["version"], "children": ["edition"]}}, "version": "fake"}
SRC = {"facts": [{"entity": "SERDE", "metric": "license", "key": None, "visibility": "public"}]}


def test_rules():
    assert CV.concept_step("What LICENSE does serde use?", "license", FAKE) == ("PASS", None)
    state, info = CV.concept_step("Tell me the metadata of serde", "license", FAKE)
    assert state == "CLARIFY_UNRESOLVED_CONCEPT" and info["matched"] == "parent" and info["options"] == ["license", "feature"]
    state, info = CV.concept_step("Is serde any good?", "license", FAKE)
    assert state == "CLARIFY_UNRESOLVED_CONCEPT" and info["matched"] == "none" and info["options"] == []
    q = {"entity": "SERDE", "metric": "license", "key": None}
    assert CV.validate("Tell me the metadata of serde", q, SRC, "V1", FAKE) == (False, "CLARIFY_UNRESOLVED_CONCEPT")
    assert CV.validate("What license does serde use?", q, SRC, "V1", FAKE) == (True, "ACCEPT")
    assert CV.validate("What license does serdo use?", q, SRC, "V1", FAKE) == (False, "REJECT_UNGROUNDED_ENTITY")


def test_structure_and_caps():
    assert sorted(c["metric"] for c in D["leaf"]) == sorted(METRIC_CUES)          # 11 leaves = schema metrics, no new metric
    assert len(D["parent"]) <= 5
    for c in D["leaf"] + D["parent"]:
        assert len(c["terms_en"]) <= 12 and len(c["terms_ko"]) <= 12
        for t in c["terms_en"] + c["terms_ko"]:
            assert t["source"] and "test" not in t["source"]
            assert not any(ch.isdigit() for ch in t["term"])
    assert all(c["parent"] in {p["concept_id"] for p in D["parent"]} for c in D["leaf"])


def test_no_package_names():
    names = set()
    for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl"):
        names.add(b["package_name"].lower())
        for f in b["source"]["facts"]:
            names |= {n for n in name_variants(f["entity"]) if len(n) >= 3}
    terms = {t["term"] for c in D["leaf"] + D["parent"] for t in c["terms_en"] + c["terms_ko"]}
    assert not terms & names


def test_matching_is_lexicon_matching():
    d = CV.load()
    for metric, terms in d["leaf"].items():
        for t in terms:
            assert CV.concept_step("xx " + t.upper() + " yy", metric)[0] == "PASS"


def test_unresolved_shows_nothing():
    base = next(b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl") if b["split"] == "dev" and b["query"]["metric"] == "license")
    item = {"request": f"Tell me about {base['package_name']}.", "nl_id": "x"}
    r = CV.uir_from_proposal_v([base["package_name"], "license", "-"], item, base, "V1")
    assert r["validator"] == "CLARIFY_UNRESOLVED_CONCEPT" and r["shown"] == []


def test_v0_mode_identical_to_stage126_on_dev():
    from projects.uir_base.electronics_research.stage126.conditions_nl import query_from
    from projects.uir_base.electronics_research.stage129.dict_build129 import dev_planner_sets
    rows, bases = dev_planner_sets()
    n = 0
    for _, _, it, prop in rows:
        q = query_from(prop) if prop else None
        if q is None:
            continue
        src = bases[it["base_id"]]["source"]
        assert CV.validate(it["request"], q, src, "V0") == validate126(it["request"], q, src)
        n += 1
    assert n > 500
