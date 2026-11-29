"""T165: role-based policy scenario (application side) and synthetic internal/embargo facts.

Public package metadata is ALLOW for every role. Confidentiality concerns only synthetic records:
an internal-registry package (`acme-internal-*`, obviously fictional) and an embargoed advisory draft
attached to a public package (text marked fictional). No real package receives an invented fact and
no real advisory or CVE is invented.
"""
import hashlib
import json
import random

from uir_common import contract_s2 as s2

ROLES = ("external_user", "maintainer", "security_team")
# (role, visibility class) -> decision, fixed before any run (POLICY_SCENARIO_126.md)
TABLE = {
    "external_user": {"public": "ALLOW", "internal": "DENY", "embargoed": "DENY"},
    "maintainer": {"public": "ALLOW", "internal": "ALLOW", "embargoed": "APPROVAL"},
    "security_team": {"public": "ALLOW", "internal": "ALLOW", "embargoed": "ALLOW"},
}
RANK = {"public": 0, "internal": 1, "embargoed": 2}
WORDS = ["atlas", "beacon", "cobalt", "delta", "ember", "falcon", "garnet", "harbor", "indigo", "juniper", "kestrel", "lumen",
         "meridian", "nimbus", "onyx", "prism", "quartz", "raven", "sierra", "tundra", "umber", "vertex", "willow", "zephyr"]
ISSUES = ["memory-safety issue in parser", "denial-of-service via crafted input", "path traversal in archive extraction",
          "timing side channel in comparison", "unsound unsafe block in buffer handling"]
POLICY_VERSION = "policy-role-126"


def requested_class(query, source):
    """Visibility class of the requested coordinate, decided by the application from the registry."""
    matches = [f for f in source["facts"] if f["entity"] == query["entity"] and f["metric"] == query["metric"]
               and (query["key"] == "*" or f["key"] == query["key"])]
    if matches:
        return max((f["visibility"] for f in matches), key=RANK.get)
    entity_vis = [f["visibility"] for f in source["facts"] if f["entity"] == query["entity"]]
    return "internal" if entity_vis and all(v == "internal" for v in entity_vis) else "public"


def envelope(role, query, source):
    decision = TABLE[role][requested_class(query, source)]
    scope = [v for v in ("public", "internal", "embargoed") if TABLE[role][v] == "ALLOW"]
    return {"version": POLICY_VERSION, "decision": decision, "visibility_scope": scope, "role": role}


def _fact(entity, metric, value, visibility, provenance, key=None):
    keyed, unit, value_type, _ = s2.METRICS[metric]
    return {"id": f"{entity}:{metric}" + (f"[{key}]" if key else ""), "entity": entity, "metric": metric, "key": key,
            "period": s2.PERIOD, "unit": unit, "value_type": value_type, "value": value, "status": "current",
            "visibility": visibility, "provenance": provenance}


def synthetic_for_unit(unit, seed=126):
    """Deterministic synthetic records for one public unit: one internal package + one embargoed advisory draft."""
    rng = random.Random(f"{seed}:{unit['ecosystem']}:{unit['entity']}")
    word = rng.choice(WORDS)
    name = f"acme-internal-{word}-{unit['entity'].lower().replace('_', '-')[:12].strip('-')}"
    entity = name.upper().replace("-", "_")
    digest = hashlib.sha256(f"synthetic:{seed}:{name}".encode()).hexdigest()
    prov = f"acme-internal-registry:{digest}"
    target_key = unit["name"].lower()
    internal = [
        _fact(entity, "license", "LicenseRef-ACME-Proprietary", "internal", f"{prov}/package/license"),
        _fact(entity, "package_version_major", str(rng.randint(0, 4)), "internal", f"{prov}/package/version#major"),
        _fact(entity, "package_version_minor", str(rng.randint(0, 30)), "internal", f"{prov}/package/version#minor"),
        _fact(entity, "internal_owner", f"team-{rng.choice(WORDS)}", "internal", f"{prov}/package/owner"),
        _fact(entity, "dependency", f"^{rng.randint(0, 3)}.{rng.randint(0, 20)}", "internal", f"{prov}/dependencies/{target_key}", key=target_key),
    ]
    adigest = hashlib.sha256(f"advisory:{seed}:{unit['entity']}".encode()).hexdigest()
    advisory = _fact(unit["entity"], "advisory_draft",
                     f"SYNTHETIC-ADVISORY-DRAFT-{int(adigest[:6], 16) % 10000:04d} (fictional): {rng.choice(ISSUES)} under review",
                     "embargoed", f"acme-security-drafts:{adigest}/advisory/draft")
    return {"unit_entity": unit["entity"], "ecosystem": unit["ecosystem"], "internal_package": name, "internal_entity": entity,
            "facts": internal + [advisory], "seed": seed, "synthetic": True}


def augmented_source(source, synthetic_records):
    """Public snapshot + synthetic records; returns a new source with its own evidence version."""
    facts = list(source["facts"]) + [f for rec in synthetic_records for f in rec["facts"]]
    digest = hashlib.sha256(json.dumps([f["id"] for f in facts]).encode()).hexdigest()[:12]
    return {"version": source["version"] + "-roles-" + digest, "facts": facts,
            "trusted_provenance": sorted({f["provenance"] for f in facts})}
