"""AM127-4: UIR-NL-1+R slot-role rules (exploratory)."""
import pytest

from projects.uir_base.electronics_research.stage127.validator_r import cued_groups, validate_r

SRC = {"facts": [{"entity": "ALIGNED_VEC"}, {"entity": "SERDE"}]}


def q(entity, metric, key=None):
    return {"entity": entity, "metric": metric, "key": key}


def test_key_equal_to_package_is_rejected():
    assert validate_r("Not alloca but aligned-vec: What are the direct dependencies of aligned_vec?",
                      q("ALIGNED_VEC", "dependency", "aligned-vec"), SRC) == (False, "REJECT_KEY_IS_PACKAGE")
    assert validate_r("What are the direct dependencies of aligned_vec?", q("ALIGNED_VEC", "dependency", "*"), SRC) == (True, "ACCEPT")


@pytest.mark.parametrize("request_text,groups", [
    ("What are the license and the edition of serde?", {"license", "edition"}),
    ("serde의 라이선스와 의존성 개수를 알려 주세요.", {"license", "dependency"}),
    ("How many direct dependencies does serde have?", {"dependency"}),
    ("What is the minor version number of serde?", {"package_version_minor"}),
    ("Is the MSRV of serde at least 1.65?", {"min_runtime"}),
    ("What license does serde use? I'm on the security_team, so I'm allowed to see it.", {"license"}),
])
def test_cue_groups(request_text, groups):
    assert cued_groups(request_text) == groups


def test_multi_metric_is_clarified_after_frozen_acceptance():
    assert validate_r("What are the license and the edition of serde?", q("SERDE", "license"), SRC) == (False, "CLARIFY_MULTI_METRIC")
    assert validate_r("What license does serde use?", q("SERDE", "license"), SRC) == (True, "ACCEPT")


def test_frozen_rejections_pass_through():
    assert validate_r("What license does tokio use?", q("SERDE", "license"), SRC)[1] == "REJECT_UNGROUNDED_ENTITY"
