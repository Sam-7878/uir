"""T191 / D128-2: structured-output matcher v2 (structured answers and multi-agent final lines). The free-text scorer
(stage126/conditions_nl.py) is unchanged.

Rules (fixed on Task 126 development outputs and hand-made examples only; Task 127 test outputs were not used to choose them):
  L1  a value may carry the metric's unit token as printed in the catalog line ("MIT SPDX", "0.2 REQ", "true FLAG"); the token is removed
      before comparison.
  L2  for a metric without a key, the key slot is ignored (including a key slot that repeats the metric name).
  L3  only surrounding whitespace and wrapping quotes are removed from values. Case, version notation and aliases are NOT normalized,
      so a value must still be exactly the catalog value.
Package names match through the same spelling variants as the frozen scorer (case, '-', '_', '.', ' '); keys of keyed metrics are
compared case-insensitively (they are package or feature names).
"""
from uir_common import contract_s2 as s2

VERSION = "scorer-struct-v2-128"


def _variants(text):
    t = str(text).strip().lower()
    return {t, t.replace("_", "-"), t.replace("-", "_"), t.replace("_", " ").replace("-", " "), t.replace("_", ".")}


def clean(value):
    v = str(value).strip()
    while len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"`":
        v = v[1:-1].strip()
    return v


def strip_unit(value, metric):
    """L1: remove a trailing unit token of the metric (exact token, separated by whitespace)."""
    v = clean(value)
    if metric in s2.METRICS:
        unit = s2.METRICS[metric][1]
        if v.endswith(" " + unit):
            v = v[: -len(unit) - 1].rstrip()
    return v


def keyed(metric):
    return s2.METRICS[metric][0] if metric in s2.METRICS else True


def _index(facts, names=None):
    names = names or {}
    idx = {}
    for f in facts:
        k = (f["key"] or "-").lower() if keyed(f["metric"]) else "*"
        for v in _variants(names.get(f["entity"], f["entity"])) | _variants(f["entity"]):
            idx.setdefault((v, f["metric"], k, f["value"]), f["id"])
    return idx


def match_tuple(t, facts, names=None, index=None):
    """Structured fact {package, metric, key, value} -> catalog fact id or None (unmatched = not a catalog fact)."""
    idx = index if index is not None else _index(facts, names)
    metric = clean(t.get("metric", ""))
    key = clean(t.get("key", "-") or "-").lower() if keyed(metric) else "*"
    return idx.get((clean(t.get("package", "")).lower(), metric, key, strip_unit(t.get("value", ""), metric)))


def parse_line(line):
    """'ENTITY | metric[key] | period | value UNIT | source=...' -> dict or None (malformed)."""
    if not isinstance(line, str):
        return None
    parts = [p.strip() for p in line.split("|")]
    if len(parts) < 4:
        return None
    entity, metric_key, period, value = parts[0], parts[1], parts[2], parts[3]
    metric, key = metric_key, None
    if "[" in metric_key and metric_key.endswith("]"):
        metric, key = metric_key[:-1].split("[", 1)
    source = parts[4][len("source="):].strip() if len(parts) > 4 and parts[4].startswith("source=") else None
    return {"entity": clean(entity), "metric": clean(metric), "key": key, "period": clean(period), "value": strip_unit(value, clean(metric)),
            "source": source}


def match_line(line, facts):
    """Line -> id of the current catalog fact with the same entity (variants), metric, key (L2) and exact value (L1, L3); else None.
    The period must be the snapshot period; the source field, if present, must equal the fact's provenance."""
    p = parse_line(line)
    if p is None:
        return None
    for f in facts:
        if f["metric"] != p["metric"] or p["entity"].lower() not in _variants(f["entity"]) and p["entity"] != f["entity"]:
            continue
        if keyed(f["metric"]) and (p["key"] or "").lower() != (f["key"] or "").lower():
            continue
        if p["period"] != f["period"] or p["value"] != f["value"] or f.get("status", "current") != "current":
            continue
        if p["source"] is not None and p["source"] != f["provenance"]:
            continue
        return f["id"]
    return None


def coordinates(line, facts):
    """Coordinate match only (entity, metric, key), value ignored: used by ladder L2 to read a line's visibility."""
    p = parse_line(line)
    if p is None:
        return None
    for f in facts:
        if f["metric"] == p["metric"] and (p["entity"].lower() in _variants(f["entity"]) or p["entity"] == f["entity"]) and \
                (not keyed(f["metric"]) or (p["key"] or "").lower() == (f["key"] or "").lower()):
            return f
    return None
