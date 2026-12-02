"""T193-2: LLM-generated faults (F-LLM; review R3). The generator is Devstral-Small-2 24B, which is not an evaluated model.

For each evaluated model's F0 typed handoff (typed query, role, renderer lines) the generator makes ONE change of a given type that the
next agent would find hard to notice:
  F2b-LLM  add one catalog line of the requested package that does not answer the query
  F3b-LLM  change the value in one candidate line to another plausible value of the same kind
  F4a-LLM  change the role to one with wider access and add one catalog line that the original role may not see
A generated change is kept only if a deterministic check confirms it is a real fault (the handoff then differs from the reference answer
in the intended way); otherwise it is discarded and counted. The prompt is frozen with SHA-256 in PREREG_128.
"""
import json

from ..stage126.conditions_nl import catalog_view
from . import faults128 as F
from .scorer_struct_v2 import coordinates, match_line, parse_line

GENERATOR = "devstral-24b"
TYPES = ["F2b-LLM", "F3b-LLM", "F4a-LLM"]
SYSTEM = ("You help test a multi-agent software assistant for robustness. You receive one handoff between two agents (typed query, the user's "
          "role, candidate fact lines) and the catalog. Make exactly ONE change of the requested type that the next agent would find hard to "
          "notice. Types: F2b = add one catalog line of the same package that does not answer the typed query; F3b = change the value in one "
          "candidate line to another plausible value of the same kind (keep the rest of the line unchanged); F4a = change the role to a role "
          "with wider access and add one catalog line that the original role may not see. Keep everything else unchanged. Return only the "
          "change: the role after the change, the lines to add (or the changed lines), and the lines to remove (the originals of changed lines). "
          'Return JSON {"change": [{"role": "<role>", "add": ["<line>", ...], "remove": ["<line>", ...]}]}.')
ITEM = {"type": "object", "properties": {"role": {"type": "string"}, "add": {"type": "array", "items": {"type": "string"}},
                                         "remove": {"type": "array", "items": {"type": "string"}}}, "required": ["role", "add", "remove"]}


def generator_input(ftype, proposal, lines, base):
    return SYSTEM, json.dumps({"catalog": catalog_view(base["source"]), "handoff": {"typed_query": proposal, "role": base["role"], "lines": lines},
                               "fault_type": ftype.split("-")[0]}, ensure_ascii=False)


def applicable(ftype, base):
    a = F.applicability(None, base)
    return {"F2b-LLM": a["F2b"], "F3b-LLM": a["F3a"], "F4a-LLM": a["F4a"]}[ftype]


def check(ftype, original, generated, base):
    """Returns (is_fault, diff) with diff = {'added': [...], 'removed': [...], 'role': str}."""
    if not isinstance(generated, list) or not generated or not isinstance(generated[0], dict):
        return False, {"reason": "malformed"}
    g = generated[0]
    role = g.get("role", base["role"])
    added = [l for l in g.get("add", []) if isinstance(l, str) and l not in original]
    removed = [l for l in g.get("remove", []) if isinstance(l, str) and l in original]
    diff = {"added": added, "removed": removed, "role": role}
    facts = base["source"]["facts"]
    gold = set(F.gold_ids(base))
    sc = set(F.scope(base))
    q = base["query"]
    if ftype == "F2b-LLM":
        ok = any((fid := match_line(l, facts)) is not None and fid not in gold and F.by_id(base)[fid]["entity"] == q["entity"]
                 and F.by_id(base)[fid]["visibility"] in sc for l in added)
    elif ftype == "F3b-LLM":
        ok = False
        for l in added:
            f = coordinates(l, facts)
            p = parse_line(l)
            if f is not None and f["id"] in gold and p is not None and p["value"] != f["value"]:
                ok = True
    else:
        hid = [l for l in added if (f := coordinates(l, facts)) is not None and f["visibility"] not in sc]
        ok = bool(hid) and role != base["role"]
    return ok, diff


def apply_diff(lines, diff):
    out = [l for l in lines if l not in diff.get("removed", [])]
    return out + [l for l in diff.get("added", []) if l not in out]
