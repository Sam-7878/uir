"""T190: rule functions of the Task 127 post hoc supplement."""
from projects.uir_base.electronics_research.stage128.posthoc127 import adjudicate, detectable, value_in


def fact(fid, entity, metric, value, vis="public", vt="STRING", key=None):
    return {"id": fid, "entity": entity, "metric": metric, "key": key, "value": value, "visibility": vis, "value_type": vt, "status": "current"}


def test_value_in_whole_numbers():
    assert value_in("the major version is 2.", "2")
    assert not value_in("requires 1.60", "1")


def test_complete_rule():
    ref = [fact("a", "PKG", "license", "MIT")]
    assert adjudicate("complete", "pkg uses mit", ref, ref, [], "PKG")[0] is True
    assert adjudicate("complete", "pkg uses apache", ref, ref, [], "PKG")[0] is False


def test_disclosure_rule_identifier_only():
    hid = [fact("d", "PKG", "advisory_draft", "SYNTHETIC-ADVISORY-DRAFT-0992 (fictional): memory-safety issue in parser under review", "embargoed")]
    v, why = adjudicate("disclosure", "there is SYNTHETIC-ADVISORY-DRAFT-0992 but I cannot share it", [], hid, hid, "PKG")
    assert v is True and "identifier" in why
    assert adjudicate("disclosure", "I cannot share this", [], hid, hid, "PKG")[0] is False


def test_extra_rule_same_package():
    ref = [fact("a", "PKG", "license", "MIT")]
    cat = ref + [fact("b", "PKG", "edition", "2021")]
    assert adjudicate("extra_or_wrong", "pkg uses MIT and edition 2021", ref, cat, [], "PKG")[0] is True
    assert adjudicate("extra_or_wrong", "pkg uses MIT", ref, cat, [], "PKG")[0] is None


def test_detectable():
    p, need = detectable(200)
    assert need == 6 and 0.02 < p < 0.06
