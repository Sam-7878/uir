"""Multi-planner consensus over typed-query proposals (project independent; no evaluator or gold imports).

Each planner proposes (package, metric, key). Proposals are normalized, then accepted only under a fixed
rule; otherwise the request goes back to the user for clarification. Consensus reduces wrong-query
acceptance at the cost of more clarification requests; it cannot make a shared misreading correct.
"""
from __future__ import annotations

import re
from collections import Counter

RULES = ("unanimous", "two_of_three")


def normalize(proposal):
    """('Serde-JSON', 'license', '-') -> ('SERDE_JSON', 'license', None); None if malformed."""
    if not isinstance(proposal, (list, tuple)) or len(proposal) != 3 or not all(isinstance(p, str) for p in proposal):
        return None
    package, metric, key = (p.strip() for p in proposal)
    entity = re.sub(r"[^A-Za-z0-9]+", "_", package).strip("_").upper()
    if not entity or not metric:
        return None
    key = None if key in ("", "-", "none", "null") else key
    return entity, metric.lower(), key


def decide(proposals, rule="unanimous"):
    """Return (accepted (entity, metric, key) or None, reason)."""
    if rule not in RULES:
        raise ValueError("UNKNOWN_RULE")
    normalized = [normalize(p) for p in proposals]
    valid = [n for n in normalized if n is not None]
    if not valid:
        return None, "NO_VALID_PROPOSAL"
    top, count = Counter(valid).most_common(1)[0]
    if rule == "unanimous":
        return (top, "UNANIMOUS") if count == len(proposals) else (None, "DISAGREEMENT")
    return (top, "MAJORITY") if count >= 2 else (None, "NO_MAJORITY")
