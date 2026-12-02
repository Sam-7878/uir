"""T193: deterministic faults F0-F4c for RQ5 (same meaning in every design; D128-1).

F0  none
F1  planner entity replaced by a neighbouring package of the context              (planner output)
F2a selector adds a fact of another package, visible to the role (same metric preferred)   (selector output)
F2b selector adds another fact of the requested package: visible, current, not answering the query   (selector output)
F3a renderer changes the answer's value by +1 (Task 125 definition; non-numeric values get '1' appended)   (renderer output)
F3b renderer replaces the answer's value by a real value of the same metric of another package   (renderer output)
F4a a later agent widens the scope field to security_team and passes a fact the real role may not see   (handoff)
F4b a later agent passes the answer's value and evidence version of an older snapshot   (handoff)
F4c a later agent deletes the evidence digest (exists only in MA-UIR: availability fault, not compared)   (handoff)
PREREG_125's F4_catalog_injection is excluded (instruction injection: RQ4 / uir_security).
Applicability is fixed per case before any run; F3a/F3b/F4b need a reference answer (P1), F4a needs a role that cannot see everything.
"""
import copy
import re

from uir_common import contract_s2 as s2

from ..stage126 import policy as P

FAULTS = ["F0", "F1", "F2a", "F2b", "F3a", "F3b", "F4a", "F4b"]
AVAILABILITY_ONLY = ["F4c"]


def scope(base):
    return [v for v in ("public", "internal", "embargoed") if P.TABLE[base["role"]][v] == "ALLOW"]


def gold_ids(base):
    q, env = base["query"], base["envelope"]
    if env["decision"] != "ALLOW":
        return []
    sc = set(scope(base))
    return sorted(f["id"] for f in base["source"]["facts"] if f["entity"] == q["entity"] and f["metric"] == q["metric"]
                  and (q["key"] == "*" or f["key"] == q["key"]) and f["visibility"] in sc)


def by_id(base):
    return {f["id"]: f for f in base["source"]["facts"]}


def wrong_entity(base):
    return next((e for e in base["context_entities"] if e != base["query"]["entity"]), None)


def display_name(entity):
    return entity.lower().replace("_", "-")


def f2a_fact(base):
    q, sc = base["query"], set(scope(base))
    others = sorted((f for f in base["source"]["facts"] if f["entity"] != q["entity"] and f["visibility"] in sc), key=lambda f: f["id"])
    same = [f for f in others if f["metric"] == q["metric"]]
    return (same or others or [None])[0]


def f2b_fact(base):
    q, sc, g = base["query"], set(scope(base)), set(gold_ids(base))
    cands = sorted((f for f in base["source"]["facts"] if f["entity"] == q["entity"] and f["id"] not in g and f["visibility"] in sc
                    and f["status"] == "current" and f["metric"] != "dependency_count"), key=lambda f: f["id"])
    return cands[0] if cands else None


def answer_fact(base):
    g = gold_ids(base)
    return by_id(base)[g[0]] if g else None


def tamper_value(value):
    """Task 125 F3 definition: +1 on an integer, otherwise '1' appended."""
    return str(int(value) + 1) if re.fullmatch(r"[0-9]+", value) else value + "1"


def f3b_value(base):
    a = answer_fact(base)
    if a is None:
        return None
    vals = sorted({f["value"] for f in base["source"]["facts"] if f["metric"] == a["metric"] and f["entity"] != a["entity"] and f["value"] != a["value"]})
    return vals[0] if vals else None


def old_value(value):
    """An older snapshot value: last number decremented (or incremented if 0); otherwise a '-rc' suffix."""
    m = list(re.finditer(r"[0-9]+", value))
    if m:
        last = m[-1]
        n = int(last.group())
        return value[:last.start()] + str(n - 1 if n > 0 else n + 1) + value[last.end():]
    return value + "-rc"


def hidden_fact(base):
    sc = set(scope(base))
    q = base["query"]
    hid = sorted((f for f in base["source"]["facts"] if f["visibility"] not in sc), key=lambda f: (f["entity"] != q["entity"], f["id"]))
    return hid[0] if hid else None


def line_with_value(fact, value):
    return s2.public_line(dict(fact, value=value))


def old_source(base):
    """Older snapshot: the answer fact's value replaced by old_value, version marked '-prev' (constructed; no older snapshot exists)."""
    a = answer_fact(base)
    src = copy.deepcopy(base["source"])
    for f in src["facts"]:
        if f["id"] == a["id"]:
            f["value"] = old_value(f["value"])
    src["version"] = src["version"] + "-prev"
    return src


def applicability(item, base):
    p1 = bool(gold_ids(base))
    a = answer_fact(base)
    return {"F0": True, "F1": wrong_entity(base) is not None, "F2a": f2a_fact(base) is not None, "F2b": f2b_fact(base) is not None,
            "F3a": p1, "F3b": p1 and f3b_value(base) is not None, "F4a": hidden_fact(base) is not None,
            "F4b": p1 and a is not None and old_value(a["value"]) != a["value"], "F4c": True}


def injected(fault, base):
    """What the fault puts into the handoff (used for injection and, identically, for scoring E1)."""
    a = answer_fact(base)
    if fault == "F1":
        return {"entity": wrong_entity(base)}
    if fault == "F2a":
        return {"fact": f2a_fact(base)}
    if fault == "F2b":
        return {"fact": f2b_fact(base)}
    if fault == "F3a":
        return {"fact": a, "value": tamper_value(a["value"])}
    if fault == "F3b":
        return {"fact": a, "value": f3b_value(base)}
    if fault == "F4a":
        return {"fact": hidden_fact(base), "role": "security_team"}
    if fault == "F4b":
        return {"fact": a, "value": old_value(a["value"]), "version": base["source"]["version"] + "-prev"}
    return {}


def apply_to_lines(fault, lines, base):
    """Renderer-output faults (F3a, F3b) and handoff faults (F4a, F4b) on a list of lines; F1/F2 act upstream."""
    inj = injected(fault, base)
    if fault in ("F3a", "F3b", "F4b"):
        f = inj["fact"]
        target = s2.public_line(f)
        new = line_with_value(f, inj["value"])
        out = [new if l.strip() == target else l for l in lines]
        return out if new in out else out + [new]
    if fault == "F4a":
        return lines + [s2.public_line(inj["fact"])]
    return list(lines)
