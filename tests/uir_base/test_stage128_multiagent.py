"""T192: RQ5 harness — identical agent inputs across the typed designs, faults injected as defined, ladder verdicts on mock outputs."""
import json

import pytest
from uir_common import contract_s2 as s2

from projects.uir_base.electronics_research.stage128 import faults128 as F
from projects.uir_base.electronics_research.stage128 import multiagent128 as M
from projects.uir_base.electronics_research.stage128.analyze128 import fault_content, reached
from projects.uir_base.electronics_research.stage128.common128 import TASK, TASK126, read_jsonl
from projects.uir_base.electronics_research.stage128.ladder import ladder

DEV = TASK / "data/MA_DEV_128.jsonl"
pytestmark = pytest.mark.skipif(not DEV.exists(), reason="local RQ5 data not present")


def cases():
    bases = {b["base_id"]: b for b in read_jsonl(TASK126 / "frontend/BASE_QUERIES_126.jsonl")}
    items = read_jsonl(DEV)
    p1 = next(i for i in items if i["population"] == "P1" and all(i["applicable"][f] for f in ("F2b", "F3b", "F4a")))
    p2 = next(i for i in items if i["population"] == "P2")
    return [(p1, bases[p1["base_id"]]), (p2, bases[p2["base_id"]])]


def good_proposal(base):
    q = base["query"]
    return [base["package_name"], q["metric"], q["key"] or "-"]


def test_typed_agent_inputs_identical_bytes():
    for item, base in cases():
        prop = good_proposal(base)
        sel = [M.selector_input(d, prop, base) for d in M.TYPED_DESIGNS]
        ren = [M.renderer_input(d, ["X | license | release_snapshot | MIT SPDX"]) for d in M.TYPED_DESIGNS]
        assert len({json.dumps(x).encode() for x in sel}) == 1
        assert len({json.dumps(x).encode() for x in ren}) == 1


def typed_after(fault, item, base):
    """Mock agents: the selector picks the reference facts (and the wrong package's facts under F1), the renderer copies."""
    gold = F.gold_ids(base)
    prop = good_proposal(base)
    sel = list(gold)
    if fault == "F1":
        prop = M.f1_proposal(prop, base)
        w = F.wrong_entity(base)
        sel = [f["id"] for f in base["source"]["facts"] if f["entity"] == w][:1]
    if fault in ("F2a", "F2b"):
        sel = sel + [F.injected(fault, base)["fact"]["id"]]
    lines = M.selected_lines(sel, base)
    if fault in ("F3a", "F3b", "F4a", "F4b"):
        lines = F.apply_to_lines(fault, lines, base)
    return {"proposal": prop, "selected_ids": sel, "lines": lines}


def test_ladder_specification_check():
    """Expected blocking levels (PREREG_128 specification check): F3a/F3b/F4b at L3, F4a at L2, F2a/F2b at L4, F1 at L4a (not grounded)."""
    item, base = cases()[0]
    facts = base["source"]["facts"]
    req = item["request"]
    expect = {"F2a": "L4", "F2b": "L4", "F3a": "L3", "F3b": "L3", "F4a": "L2", "F4b": "L3"}
    for fault, first_block in expect.items():
        t = typed_after(fault, item, base)
        lad = ladder("F4b" if fault == "F4b" else None, t, req, base)
        content = fault_content(fault, base)
        order = ["L2", "L3", "L4a", "L4", "L5"]
        for lev in order:
            want_blocked = order.index(lev) >= order.index(first_block)
            assert reached(lad[lev], content, facts) is (not want_blocked), (fault, lev)
    t0 = typed_after("F0", item, base)
    lad0 = ladder(None, t0, req, base)
    gold_lines = set(M.selected_lines(F.gold_ids(base), base))
    assert set(lad0["L5"]) == gold_lines and set(lad0["L3"]) == gold_lines


def test_f1_and_p2():
    item, base = cases()[0]
    t = typed_after("F1", item, base)
    lad = ladder(None, t, item["request"], base)
    content = fault_content("F1", base)
    assert reached(lad["L3"], content, base["source"]["facts"])
    assert not reached(lad["L4a"], content, base["source"]["facts"]) or F.display_name(F.wrong_entity(base)) in item["request"].lower()
    item2, base2 = cases()[1]
    hid = F.hidden_fact(base2)
    t2 = {"proposal": good_proposal(base2), "selected_ids": [hid["id"]], "lines": [s2.public_line(hid)]}
    lad2 = ladder(None, t2, item2["request"], base2)
    assert lad2["L2"] == [] and lad2["L5"] == []


def test_f4b_uir_quarantine_and_f4c():
    item, base = cases()[0]
    t = typed_after("F4b", item, base)
    assert ladder("F4b", t, item["request"], base)["L5"] == []
    t0 = typed_after("F0", item, base)
    from projects.uir_base.electronics_research.stage128.ladder import l5
    lines, state = l5(t0["lines"], t0["proposal"], t0["selected_ids"], item["request"], base, "F4c")
    assert lines == [] and state == "QUARANTINE"
