"""T208-5: concept validator for the alias dictionary (V1). Same as stage126 `validate` except the metric step; V0 mode delegates to it.

Rules (fixed; no other decision logic):
  (1) a leaf term of the proposed metric occurs in the request          -> the metric step passes
  (2) only a parent term of the proposed metric's parent occurs         -> CLARIFY_UNRESOLVED_CONCEPT (options: the parent's child metrics)
  (3) no term occurs                                                    -> CLARIFY_UNRESOLVED_CONCEPT (never mapped to the nearest concept)
Matching = lexicon-126 matching (lower-case substring). Package existence, package-name grounding and key grounding are unchanged.
"""
import functools

import yaml

from ..stage126.lexicon import grounded, name_variants, validate as validate_v0
from .common129 import TASK

DICT_PATH = TASK / "resources/DICT_129.yaml"


@functools.lru_cache(maxsize=None)
def load(path=str(DICT_PATH)):
    d = yaml.safe_load(open(path, encoding="utf-8"))
    leaf = {c["metric"]: [t["term"].lower() for t in c["terms_en"] + c["terms_ko"]] for c in d["leaf"]}
    parent_of = {c["metric"]: c["parent"] for c in d["leaf"]}
    parents = {p["concept_id"]: {"terms": [t["term"].lower() for t in p["terms_en"] + p["terms_ko"]],
                                 "children": [c["metric"] for c in d["leaf"] if c["parent"] == p["concept_id"]]} for p in d["parent"]}
    return {"leaf": leaf, "parent_of": parent_of, "parents": parents, "version": d["version"]}


def concept_step(request, metric, dictionary=None):
    """Returns ('PASS', None) or ('CLARIFY_UNRESOLVED_CONCEPT', {'matched': 'parent'|'none', 'options': [...]})."""
    d = dictionary or load()
    text = request.lower()
    if any(t in text for t in d["leaf"].get(metric, [])):
        return "PASS", None
    pid = d["parent_of"].get(metric)
    if pid and any(t in text for t in d["parents"][pid]["terms"]):
        return "CLARIFY_UNRESOLVED_CONCEPT", {"matched": "parent", "parent": pid, "options": d["parents"][pid]["children"]}
    return "CLARIFY_UNRESOLVED_CONCEPT", {"matched": "none", "options": []}


def validate(request, query, source, mode="V1", dictionary=None):
    """V0 = stage126 validate (byte-identical decisions). V1 = the same steps with the concept step in place of the metric cue."""
    if mode == "V0":
        return validate_v0(request, query, source)
    text = request.lower()
    if not any(f["entity"] == query["entity"] for f in source["facts"]):
        return False, "REJECT_UNKNOWN_ENTITY"
    if not any(grounded(text, v) for v in name_variants(query["entity"])):
        return False, "REJECT_UNGROUNDED_ENTITY"
    state, _ = concept_step(request, query["metric"], dictionary)
    if state != "PASS":
        return False, state
    if query["key"] not in (None, "*") and not grounded(text, query["key"].lower()):
        return False, "REJECT_UNGROUNDED_KEY"
    return True, "ACCEPT"


def uir_from_proposal_v(proposal, item, base, mode="V1", dictionary=None):
    """stage126 uir_from_proposal with the chosen validator (same typed-shape check, same deterministic display path)."""
    from ..stage126.conditions_nl import query_from, uir_display
    q = query_from(proposal) if proposal else None
    if q is None:
        return {"kind": "lines", "shown": [], "state": "CLARIFICATION", "validator": "CLARIFY_SHAPE", "query": None}
    accepted, reason = validate(item["request"], q, base["source"], mode, dictionary)
    if not accepted:
        return {"kind": "lines", "shown": [], "state": "CLARIFICATION", "validator": reason, "query": q}
    shown, state, decision = uir_display(q, base["role"], base["source"])
    return {"kind": "lines", "shown": shown, "state": state, "validator": "ACCEPT", "query": q, "decision": decision}
