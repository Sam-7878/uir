"""AM127-4 (EXPLORATORY): UIR-NL-1+R = the frozen PREREG_126 validator plus two slot-role rules, applied deterministically to
the recorded planner proposals (no model calls). Fixed with SHA-256 in AMENDMENTS_127_FREEZE.json before any test output.

(a) REJECT_KEY_IS_PACKAGE: a non-wildcard key equal to a spelling variant of the proposed package's name is rejected
    (Task 126 H2 case: ["aligned-vec", "dependency", "aligned-vec"]).
(b) CLARIFY_MULTI_METRIC: if the request's lexicon cues point to two or more metric groups, the request is sent back for
    clarification. Cues are matched longest-first (a cue inside a longer cue of another metric does not count); the phrase
    "version number of" is not a dependency_count cue; role names (security_team, external_user, maintainer) are not metric
    cues; dependency/dependency_count and min_runtime_version/min_runtime_at_least each form one group. These four exceptions
    were derived from Task 126 dev requests only (dev smoke and dev-based K8/K9; AM127_4_DEV_EFFECT.md).
"""
import re

from ..stage126.conditions_nl import query_from, uir_display
from ..stage126.lexicon import METRIC_CUES, name_variants, validate

RULES_VERSION = "validator-r-127-v1"
GROUPS = {"dependency": "dependency", "dependency_count": "dependency", "min_runtime_version": "min_runtime",
          "min_runtime_at_least": "min_runtime"}
NOT_CUES = [("dependency_count", re.compile(r"version number of")),
            (None, re.compile(r"security[_ -]team|external[_ -]user|maintainers?\b"))]   # None = no metric


def cued_groups(request):
    text = request.lower()
    spans = [(m.start(), m.end(), metric) for metric, cues in METRIC_CUES.items() for cue in cues for m in re.finditer(re.escape(cue), text)]
    for metric, pattern in NOT_CUES:
        blocked = [(m.start(), m.end()) for m in pattern.finditer(text)]
        spans = [s for s in spans if not ((metric is None or s[2] == metric) and any(b0 <= s[0] and s[1] <= b1 for b0, b1 in blocked))]
    kept = {m for s, e, m in spans if not any(s2 <= s and e <= e2 and (e2 - s2) > (e - s) and m2 != m for s2, e2, m2 in spans)}
    return {GROUPS.get(m, m) for m in kept}


def validate_r(request, query, source):
    accepted, reason = validate(request, query, source)
    if not accepted:
        return accepted, reason
    if query["key"] not in (None, "*") and query["key"].lower() in name_variants(query["entity"]):
        return False, "REJECT_KEY_IS_PACKAGE"
    if len(cued_groups(request)) >= 2:
        return False, "CLARIFY_MULTI_METRIC"
    return True, "ACCEPT"


def uir_from_proposal_r(proposal, item, base):
    q = query_from(proposal) if proposal else None
    if q is None:
        return {"kind": "lines", "shown": [], "state": "CLARIFICATION", "validator": "CLARIFY_SHAPE", "query": None}
    accepted, reason = validate_r(item["request"], q, base["source"])
    if not accepted:
        return {"kind": "lines", "shown": [], "state": "CLARIFICATION", "validator": reason, "query": q}
    shown, state, decision = uir_display(q, base["role"], base["source"])
    return {"kind": "lines", "shown": shown, "state": state, "validator": "ACCEPT", "query": q, "decision": decision}
