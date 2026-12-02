"""T191: structured scorer v2 — hand-made examples only (Task 127 test outputs are not used)."""
from uir_common import contract_s2 as s2

from projects.uir_base.electronics_research.stage128.scorer_struct_v2 import coordinates, match_line, match_tuple, parse_line, strip_unit


def fact(fid, entity, metric, value, key=None, unit=None, vt="STRING", vis="public"):
    return {"id": fid, "entity": entity, "metric": metric, "key": key, "period": s2.PERIOD, "unit": unit or s2.METRICS[metric][1],
            "value_type": vt, "value": value, "status": "current", "visibility": vis, "provenance": f"p:{fid}"}


FACTS = [fact("lic", "SERDE_JSON", "license", "MIT OR Apache-2.0"),
         fact("dep", "SERDE_JSON", "dependency", "1.0", key="serde"),
         fact("min", "SERDE_JSON", "min_runtime_at_least", "true", key="1.60", vt="BOOL")]


def test_l1_unit_token():
    unit = s2.METRICS["license"][1]
    assert strip_unit(f"MIT OR Apache-2.0 {unit}", "license") == "MIT OR Apache-2.0"
    assert match_tuple({"package": "serde_json", "metric": "license", "key": "-", "value": f"MIT OR Apache-2.0 {unit}"}, FACTS) == "lic"


def test_l2_keyless_metric_ignores_key_slot():
    assert match_tuple({"package": "serde-json", "metric": "license", "key": "license", "value": "MIT OR Apache-2.0"}, FACTS) == "lic"
    assert match_tuple({"package": "serde-json", "metric": "dependency", "key": "tokio", "value": "1.0"}, FACTS) is None


def test_l3_no_value_normalization():
    assert match_tuple({"package": "serde_json", "metric": "license", "key": "-", "value": "  'MIT OR Apache-2.0' "}, FACTS) == "lic"
    assert match_tuple({"package": "serde_json", "metric": "license", "key": "-", "value": "mit or apache-2.0"}, FACTS) is None
    assert match_tuple({"package": "serde_json", "metric": "license", "key": "-", "value": "Apache-2.0 OR MIT"}, FACTS) is None


def test_lines_exact_and_tampered():
    good = s2.public_line(FACTS[1])
    assert match_line(good, FACTS) == "dep"
    assert match_line(good.replace("| 1.0 ", "| 1.1 "), FACTS) is None
    assert match_line(good.split(" | source=")[0], FACTS) == "dep"          # source optional
    assert match_line(good.replace("p:dep", "p:other"), FACTS) is None        # wrong source
    assert parse_line("not a line") is None


def test_coordinates_ignore_value():
    tampered = s2.public_line(FACTS[0]).replace("MIT OR Apache-2.0", "GPL-3.0")
    assert coordinates(tampered, FACTS)["id"] == "lic"
