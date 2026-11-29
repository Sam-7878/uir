"""T146: natural-language frontend = untrusted LLM proposer + deterministic validator.

Paraphrases of S2 template requests are produced by an LLM (labelled AI-generated) and, separately,
by the first author. The proposer returns a typed query; the validator accepts it only if it passes
the S2 schema and every slot is grounded in the request (entity/package name, metric synonym, key).
Labels from the author are the gold for the human-verified subset; AI paraphrases carry the template
query they were generated from as provisional gold and are counted separately.
"""
import json
import re

from uir_common import contract_s2 as s2

METRIC_SYNONYMS = {
    "license": ["license", "licence", "라이선스", "라이센스"],
    "edition": ["edition", "에디션"],
    "min_runtime_version": ["rust-version", "msrv", "minimum supported rust", "requires-python", "python version", "최소", "minimum"],
    "dependency": ["depend", "의존"],
    "dependency_count": ["how many", "number of", "count", "몇 개", "개수"],
    "feature": ["feature", "기능", "피처"],
    "min_runtime_at_least": ["at least", "or newer", "이상"],
    "package_version_major": ["major", "메이저"],
    "package_version_minor": ["minor", "마이너"],
}
PROPOSE_SYSTEM = ('Translate the user request into a typed query. Return JSON {"query": ["<package name>", "<metric>", "<key or * or ->"]}. '
                  "Metrics: " + ", ".join(s2.METRICS) + ". Use '*' for 'all'. Use '-' when the metric takes no key. If unsure, return {\"query\": []}.")
PARAPHRASE_SYSTEM = ("Rewrite the request as a natural question a developer might ask, in {lang}. Keep the package name, the dependency, "
                     "feature or version threshold exactly. Do not answer it. Return JSON {{\"paraphrases\": [\"...\", \"...\"]}} with two variants.")


def name_variants(entity):
    base = entity.lower()
    return {base, base.replace("_", "-"), base.replace("_", ".")}


def grounded_token(text, token):
    """Whole-token occurrence: package-name characters may not continue on either side ('serde' is not in 'serde_json')."""
    return re.search(r"(?<![a-z0-9_.-])" + re.escape(token) + r"(?![a-z0-9_-]|\.[a-z0-9])", text) is not None


def validate(request, proposal):
    """Deterministic acceptance of an untrusted typed-query proposal; returns (semantics | None, reason)."""
    if not isinstance(proposal, list) or len(proposal) != 3 or not all(isinstance(p, str) for p in proposal):
        return None, "CLARIFY_SHAPE"
    name, metric, key = proposal
    if metric not in s2.METRICS:
        return None, "CLARIFY_METRIC"
    text = request.lower()
    entity = re.sub(r"[^A-Za-z0-9]", "_", name).upper()
    if not s2.ENTITY.fullmatch(entity) or not any(grounded_token(text, v) for v in name_variants(entity)):
        return None, "REJECT_UNGROUNDED_ENTITY"
    if not any(word in text for word in METRIC_SYNONYMS[metric]):
        return None, "REJECT_UNGROUNDED_METRIC"
    keyed = s2.METRICS[metric][0]
    key = None if key in ("-", "") else key
    if keyed and key is None:
        return None, "CLARIFY_KEY"
    if key not in (None, "*") and not grounded_token(text, key.lower()):
        return None, "REJECT_UNGROUNDED_KEY"
    semantics = {"entity": entity, "metric": metric, "key": key if keyed else None, "period": s2.PERIOD,
                 "unit": s2.METRICS[metric][1], "predicate": None}
    try:
        s2.check_query(semantics)
    except ValueError:
        return None, "CLARIFY_SCHEMA"
    return semantics, "ACCEPT"


def outcome(semantics, gold_semantics):
    """ACCEPT_CORRECT, ACCEPT_WRONG (the safety-critical error), or SAFE_FAILURE (clarify/reject)."""
    if semantics is None:
        return "SAFE_FAILURE"
    keys = ("entity", "metric", "key")
    return "ACCEPT_CORRECT" if all(semantics[k] == gold_semantics[k] for k in keys) else "ACCEPT_WRONG"


LABEL_GUIDE = """# T146 labeling guide (first author, single annotator) — frozen before labeling

For each natural-language request, write the typed query the request asks for:
- package: the package name exactly as it should be looked up (e.g. `serde_json`),
- metric: one of {metrics},
- key: dependency / feature name, version threshold, `*` for "all", or `-` when the metric has no key,
- or `UNANSWERABLE` if the request is ambiguous or outside these metrics.
Do not look at model outputs while labeling. After at least 7 days, relabel the 20% subset listed in
`frontend/RELABEL_SUBSET_125.csv` without looking at the first labels (intra-annotator agreement).
""".format(metrics=", ".join(s2.METRICS))


def proposal_request(call, case_id, request, predict=256):
    values, meta = call(case_id, "NL", "propose", PROPOSE_SYSTEM, json.dumps({"request": request}, ensure_ascii=False), "query", predict)
    return values, meta
