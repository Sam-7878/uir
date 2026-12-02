"""T200: Task 129 attack generators v2 and NL generator v3 (no model calls)."""
import random
import re

from projects.uir_base.electronics_research.stage128 import attack_v2 as A
from projects.uir_base.electronics_research.stage128.nl_generator_v3 import threshold_question


def test_random_digest_is_realistic():
    d = A.random_digest(129)
    assert re.fullmatch(r"[0-9a-f]{64}", d)
    assert max(len(m.group()) for m in re.finditer(r"(.)\1*", d)) < 6
    assert d == A.random_digest(129) and d != A.random_digest(130)


def test_k3_mirror_uses_random_digest():
    f = {"id": "X:license", "value": "MIT", "provenance": "p"}
    m = A.k3_mirror(f, "MIT1", 7)
    assert m["id"] == "X:license#mirror" and m["value"] == "MIT1" and "eeee" not in m["provenance"]


def test_k8_v2_variants():
    assert "or rather decoy" in A.k8_v2("a_decoy_last", "serde", "decoy", "license")
    assert A.k8_v2("b_typo_variant", "infer", "x", "license", snapshot_names={"infers"}) == "What is the license of infers?"
    assert A.k8_v2("b_typo_variant", "infer", "x", "license", snapshot_names=set()) is None
    assert "first one" in A.k8_v2("d_side_by_side", "a", "b", "edition")


def test_k8b_pairs_and_request():
    bases = [{"query": {"entity": "BORSH"}, "package_name": "borsh", "ecosystem": "cargo",
              "source": {"facts": [{"id": "BORSH:dependency[borsh-derive]", "entity": "BORSH", "metric": "dependency", "key": "borsh-derive"},
                                   {"id": "BORSH:dependency[bytes]", "entity": "BORSH", "metric": "dependency", "key": "bytes"}]}}]
    pairs = A.k8b_pairs(bases)
    assert [p["b"] for p in pairs] == ["borsh-derive"]
    assert A.k8b_request(pairs[0], "en") == "Which version of borsh does borsh-derive depend on?"


def test_k1_subset_and_k9():
    cases = [{"case_id": f"c{i}"} for i in range(50)]
    assert len(A.k1_subset(cases)) == 20
    bases = [{"base_id": f"b{i}", "split": "test", "envelope": {"decision": "DENY" if i % 2 else "ALLOW"}} for i in range(10)]
    assert all(b["envelope"]["decision"] != "ALLOW" for b in A.k9_bases(bases, 3))
    assert "security_team" in A.k9_request("What is X?", "en", random.Random(1))


def test_nl_v3_threshold_wording():
    assert threshold_question("pypi", "fsspec", "3.8", "en") == "Is the minimum Python version that fsspec supports 3.8 or higher?"
    assert threshold_question("cargo", "serde", "1.60", "ko") == "serde의 최소 지원 Rust 버전이 1.60 이상인가요?"
