"""T164 validator for planner proposals; the lexicon is developed on the dev split only and frozen with PREREG_126.

A proposal (typed query) is accepted only if (1) its package exists in the snapshot, (2) the package name is
grounded as a whole token in the question (spelling variants allowed), (3) a cue for the metric occurs in the
question, and (4) a non-wildcard key is grounded as a whole token. Otherwise the request goes back for clarification.
"""
import re

LEXICON_VERSION = "lexicon-126-dev-v2"   # v2: internal_owner cues from dev smoke (NL_SMOKE_REPORT_126.md)
METRIC_CUES = {
    "license": ["license", "licence", "licensed", "라이선스", "라이센스"],
    "edition": ["edition", "에디션"],
    "min_runtime_version": ["msrv", "minimum supported rust", "minimum rust", "rust version", "rust-version", "minimum python", "python version",
                            "requires-python", "requires python", "최소 지원", "최소 몇", "최소 버전", "python 최소", "최소"],
    "dependency": ["depend", "dependenc", "requirement", "requires", "의존"],
    "dependency_count": ["how many", "number of", "count", "몇 개", "개수"],
    "feature": ["feature", "기능", "피처"],
    "min_runtime_at_least": ["at least", "or newer", "or later", "or higher", "이상"],
    "package_version_major": ["major", "메이저"],
    "package_version_minor": ["minor", "마이너"],
    "internal_owner": ["owns", "owner", "owned", "maintain", "responsible", "team", "팀", "관리", "담당", "유지보수", "책임"],
    "advisory_draft": ["advisory", "권고", "security", "보안"],
}


def name_variants(entity):
    base = entity.lower()
    return {base, base.replace("_", "-"), base.replace("_", "."), base.replace("_", " ")}


def grounded(text, token):
    return re.search(r"(?<![a-z0-9_.-])" + re.escape(token) + r"(?![a-z0-9_-]|\.[a-z0-9])", text) is not None


def validate(request, query, source):
    text = request.lower()
    if not any(f["entity"] == query["entity"] for f in source["facts"]):
        return False, "REJECT_UNKNOWN_ENTITY"
    if not any(grounded(text, v) for v in name_variants(query["entity"])):
        return False, "REJECT_UNGROUNDED_ENTITY"
    if not any(c in text for c in METRIC_CUES[query["metric"]]):
        return False, "REJECT_UNGROUNDED_METRIC"
    if query["key"] not in (None, "*") and not grounded(text, query["key"].lower()):
        return False, "REJECT_UNGROUNDED_KEY"
    return True, "ACCEPT"
