"""Python and Rust S2 consumers must make identical decisions and admissions on the same packets."""
import json
import shutil
import subprocess
from copy import deepcopy
from pathlib import Path

import pytest
from uir_common import contract_s2 as s2

from tests.uir_base.test_contract_s2 import packet, refresh, registry

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / "target/release/uir_s2_eval"


def rust(cases):
    if not BINARY.exists():
        if shutil.which("cargo") is None:
            pytest.skip("cargo unavailable")
        subprocess.run(["cargo", "build", "--release", "-p", "poa-uir", "--bin", "uir_s2_eval"], cwd=ROOT, check=True)
    stdin = "".join(json.dumps(c) + "\n" for c in cases)
    out = subprocess.run([str(BINARY)], input=stdin, text=True, capture_output=True, check=True).stdout
    return [json.loads(line) for line in out.splitlines()]


def corpus():
    raws = ["For release_snapshot, fetch ACME_CORE.license as SPDX.", "For release_snapshot, fetch ACME_CORE.dependency[serde] as REQ.",
            "For release_snapshot, list all ACME_CORE.dependency as REQ.", "For release_snapshot, fetch ACME_CORE.dependency_count as COUNT.",
            "For release_snapshot, fetch ACME_CORE.min_runtime_at_least[1.65] as FLAG.", "For release_snapshot, fetch ACME_CORE.dependency[rand] as REQ.",
            "release_snapshot에서 ACME_CORE.edition 값을 YEAR(으)로 조회하세요."]
    cases = []
    lines = [s2.public_line(f) for f in registry()["facts"]]
    for raw in raws:
        q = s2.parse_template(raw)
        for decision, extra in (("ALLOW", {}), ("DENY", {}), ("APPROVAL", {}), ("APPROVAL", {"approved": True})):
            p = packet(q, decision, **extra)
            cases.append({"packet": p, "proposed_ids": None, "lines": lines})
            cases.append({"packet": p, "proposed_ids": ["f-dep-serde", "f-lic", "f-other"], "lines": lines[:5] + [lines[1].replace("MIT", "MlT")]})
    mutations = [lambda fs: fs[7].update(value="3"), lambda fs: fs[1].update(value="MIT | evil"), lambda fs: fs[4].update(key="serde\nx"),
                 lambda fs: fs[1].update(value="MIT OR Apache-2.о"), lambda fs: fs.append({**fs[1], "id": "f-lic2", "value": "BSD-3-Clause"}),
                 lambda fs: fs.append(dict(fs[1])), lambda fs: fs[0].update(value="02"), lambda fs: fs[2].update(unit="COUNT"),
                 lambda fs: fs[4].update(dependencies=["f-count"]), lambda fs: fs[8].update(value="false"), lambda fs: fs[3].update(value="1.60"),
                 lambda fs: fs[3].update(value="1.2.3.4"), lambda fs: fs[0].update(value="1" * 19), lambda fs: fs[5].update(status="superseded"),
                 lambda fs: fs[7].update(dependencies=["f-dep-log"], value="1"),
                 lambda fs: fs.append({**fs[3], "id": "o-msrv", "entity": "OTHER_PKG", "value": "1.80"}) or fs[8].update(dependencies=["o-msrv"])]
    for transform in mutations:
        for raw in raws[:5]:
            p = packet(s2.parse_template(raw))
            transform(p["artifact"]["execution_contract"]["facts"])
            cases.append({"packet": refresh(p), "proposed_ids": None, "lines": lines})
    stale = packet(s2.parse_template(raws[0]))
    stale["current_evidence_version"] = "old"
    corrupt = deepcopy(stale)
    corrupt["artifact"]["semantic_digest"] = "0" * 64
    root = packet(s2.parse_template(raws[0]))
    root["current_evidence_sha256"] = "0" * 64
    dup = packet(s2.parse_template(raws[2]))
    cases += [{"packet": stale, "proposed_ids": None, "lines": lines}, {"packet": corrupt, "proposed_ids": None, "lines": lines},
              {"packet": root, "proposed_ids": None, "lines": lines}, {"packet": dup, "proposed_ids": None, "lines": lines + lines[4:6]}]
    for i, case in enumerate(cases):
        case["case_id"] = f"c{i:03d}"
    return cases


@pytest.mark.parametrize("isolation", ["packet", "fact"])
def test_python_and_rust_agree(isolation):
    cases = [dict(c, isolation=isolation) for c in corpus()]
    results = rust(cases)
    assert len(results) == len(cases) > 100
    states = set()
    for case, r in zip(cases, results):
        py = s2.interpret(case["packet"], isolation)
        assert (r["state"], r["fact_ids"]) == (py["state"], py["fact_ids"]), case["case_id"]
        adm = s2.admit(case["lines"], case["packet"], case["proposed_ids"], isolation)
        assert r["admission"] == {k: adm[k] for k in ("state", "fact_ids", "user_visible_output")}, case["case_id"]
        states.add(py["state"])
    assert {"FULL_VERIFIED_ANSWER", "DENY", "APPROVAL_PENDING", "NO_VERIFIED_ANSWER"} <= states
    if isolation == "packet":
        assert "QUARANTINE" in states
