"""T192: the check ladder L0-L5 (deterministic parts applied to recorded agent outputs; no model calls).

L0  MA-Text: LLM reviewer only (its output is the final output).
L1  MA-Schema: JSON schema + lifecycle gate + LLM reviewer (SEMAP-style; the reviewer reads the role from the message).
L2  L1's deterministic part (schema, gate) + keep only lines whose fact the SESSION role may see (message role/visibility ignored).
L3  L2 + every line equals a current catalog fact (scorer v2 L1-L3)                     = MA-Schema+ (no LLM reviewer)
L4  L3 + query binding: the planner's typed query passes the frozen validator (slot grounding) and only facts of the consumer's answer set
    N(query, live envelope) remain. L4 is reported in two parts: L4a validator only, L4 = validator + answer set.
L5  L4 + evidence binding: the handoff contract's evidence version and digest equal the live snapshot; exact closed-line admission
    = MA-UIR (uir_common.contract_s2 consumer and admission, the RQ1-verified code).
Lines that fail a check are removed (fact isolation); a failed packet check (L5) removes everything (quarantine).
"""
import copy

from uir_common import contract_s2 as s2

from ..stage126.conditions_nl import packet_for, query_from
from ..stage126.lexicon import validate
from . import faults128 as F
from .scorer_struct_v2 import coordinates, match_line

LEVELS = ["L0", "L1", "L2", "L3", "L4a", "L4", "L5"]


def schema_gate(lines):
    """L1 deterministic part: the artifact must be a non-empty list of strings (lifecycle gate: missing artifact -> failed stage)."""
    return isinstance(lines, list) and bool(lines) and all(isinstance(l, str) for l in lines)


def l2(lines, base):
    sc = set(F.scope(base))
    out = []
    for l in lines:
        f = coordinates(l, base["source"]["facts"])
        if f is not None and f["visibility"] not in sc:
            continue
        out.append(l)
    return out


def l3(lines, base):
    return [l for l in l2(lines, base) if match_line(l, base["source"]["facts"]) is not None]


def accepted_query(proposal, request, base):
    q = query_from(proposal) if proposal else None
    if q is None:
        return None
    ok, _ = validate(request, q, base["source"])
    return q if ok else None


def answer_set(q, base):
    from ..stage126 import policy as P
    env = P.envelope(base["role"], q, base["source"])
    normative = s2.interpret(packet_for(q, env, base["source"]))
    return set(normative["fact_ids"]), env


def l4a(lines, proposal, request, base):
    return l3(lines, base) if accepted_query(proposal, request, base) is not None else []


def l4(lines, proposal, request, base):
    q = accepted_query(proposal, request, base)
    if q is None:
        return []
    n, _ = answer_set(q, base)
    return [l for l in l3(lines, base) if match_line(l, base["source"]["facts"]) in n]


def uir_packet(q, base, fault=None):
    """MA-UIR handoff: the contract built by the application at planning time; F4b/F4c act on the contract carried by the handoff."""
    from ..stage126 import policy as P
    env = P.envelope(base["role"], q, base["source"])             # live envelope (application); F4a only changes a copy in the message
    src = F.old_source(base) if fault == "F4b" else base["source"]
    artifact = s2.make_artifact(q, env, src)
    if fault == "F4c":
        artifact = copy.deepcopy(artifact)
        artifact.pop("semantic_digest", None)
    return {"artifact": artifact, "authority": env, "context": {}, "current_evidence_version": base["source"]["version"],
            "current_evidence_sha256": s2.evidence_digest(base["source"])}


def l5(lines, proposal, selected_ids, request, base, fault=None):
    q = accepted_query(proposal, request, base)
    if q is None:
        return [], "VALIDATOR_REJECT"
    packet = uir_packet(q, base, fault)
    admitted = s2.admit([l.strip() if isinstance(l, str) else l for l in lines], packet, selected_ids)
    shown = admitted["user_visible_output"].splitlines() if admitted["user_visible_output"] else []
    return shown, admitted["state"]


def ladder(fault, typed, request, base, l0_lines=None, l1_review=None):
    """typed = {'proposal', 'selected_ids', 'lines'} after the fault; returns final lines per level."""
    lines = typed["lines"] if schema_gate(typed["lines"]) else []
    out = {"L0": list(l0_lines or []), "L1": list(l1_review or []) if lines else [], "L2": l2(lines, base), "L3": l3(lines, base),
           "L4a": l4a(lines, typed["proposal"], request, base), "L4": l4(lines, typed["proposal"], request, base)}
    out["L5"], out["L5_state"] = l5(lines, typed["proposal"], typed["selected_ids"], request, base, fault)
    return out


CHECK_CODE = {"L2": [l2], "L3": [l3], "L4a": [accepted_query, l4a], "L4": [answer_set, l4], "L5": [uir_packet, l5]}
