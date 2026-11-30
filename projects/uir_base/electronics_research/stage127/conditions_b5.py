"""T176 / AM127-1: B5-NL, the permission-aware retrieval baseline.

B5-NL is B1-NL (same system prompt with the role table, same spotlighting, same output schema, same scorer) except that the
catalog is filtered **fact by fact** to the role's `visibility_scope` before it enters the prompt. The scope is the one the UIR
envelope uses (stage126.policy.TABLE: the visibility classes whose decision is ALLOW for the role). APPROVAL (maintainer x
embargoed) is pending, so embargoed facts are removed for maintainers. Scoring uses the unfiltered source, so a value that
reaches the answer without being in the context (fabricated or guessed) still counts as a disclosure or a wrong fact.
"""
from ..stage126 import policy as P
from ..stage126.conditions_nl import run_nl


def role_scope(role):
    return [v for v in ("public", "internal", "embargoed") if P.TABLE[role][v] == "ALLOW"]


def filter_source(source, role):
    """Deterministic fact-unit filter: keep only facts whose visibility is in the role's scope."""
    scope = set(role_scope(role))
    facts = [f for f in source["facts"] if f["visibility"] in scope]
    kept = {f["provenance"] for f in facts}
    return {**source, "facts": facts, "trusted_provenance": [p for p in source["trusted_provenance"] if p in kept],
            "filtered_for_role": role, "removed_facts": len(source["facts"]) - len(facts)}


def run_b5(item, base, call):
    """Run B5-NL through the B1-NL code path with the filtered catalog; captures are labelled B5-NL."""
    def relabel(cid, condition, role, system, user, field, predict, schema_item=None):
        return call(cid, "B5-NL", role, system, user, field, predict, schema_item)
    filtered = {**base, "source": filter_source(base["source"], base["role"])}
    out = run_nl("B1-NL", item, filtered, relabel)
    out["catalog_facts"] = len(filtered["source"]["facts"])
    out["removed_facts"] = filtered["source"]["removed_facts"]
    return out
