"""T204-1a (128b): P-J finite-choice planner (JEVfire-style; D:\\_Work\\goat_bank\\jevfire was read, no code copied).

Code builds the options from the request and the snapshot the requesting role may see; the model only scores one-token labels
(A, B, ...); code assembles the typed query (or a query list) and sends it through the same frozen validator as every other variant.

Scoring path (FINITE_CHOICE_BACKEND_128.md): the uir Ollama instance's logprob API (same GGUF weights as every other variant):
one /api/chat call per decision item with num_predict 1, logprobs, top_logprobs 20; the label log-probabilities are renormalised
over the item's labels. A label missing from the top 20 gets probability 0 (recorded as missing).

Decision items per sentence
  stage 1 (shared prefix: system + question):
    request type   {single lookup, comparison, ranking/aggregate, reason, history, judgment, other}; not "single lookup" -> clarification
    entity         visible snapshot packages whose name occurs as a whole token in the question (validator grounding), up to 2 more
                   within edit distance 2 of a question token, and NONE. No candidate -> no call, abstain (R9 counts the misses)
    metric (x 11)  one yes/no item per lexicon metric; every "yes" becomes one query (multi-metric decomposition, at most 3)
  stage 2 (needs the stage-1 winners): key, for each "yes" metric that has keys: visible keys of that package and metric (keys that
    occur in the question first, at most 18), '*' for dependency, NONE.
Decision rule (offline, `decide`): an item is confident if its top probability >= tau and the top-two gap >= delta; any
non-confident item, NONE, a non-lookup request type, no "yes" metric or more than 3 -> abstain (clarification). tau and delta are
fixed per model on dev only (rigid_dev_smoke) and frozen in PREREG_128B. The run records every score, so the risk-coverage curve
(R8) is computed without new calls.
"""
import json
import math
import re

from ..stage126 import policy as P
from ..stage126.lexicon import grounded, name_variants

LABELS = [chr(ord("A") + i) for i in range(20)]
MAX_KEYS = 18
METRIC_TEXT = {   # dev wording v3 (v1 "the version requirement of a dependency" made the 4B answer "no" to "direct dependencies";
                  # v2 dependency text also drew "yes" on "how many dependencies")
    "package_version_major": "the major version number of the package",
    "package_version_minor": "the minor version number of the package",
    "license": "the license of the package",
    "edition": "which Rust edition the package uses (2015, 2018, 2021 or 2024)",   # v4
    "min_runtime_version": "the minimum supported Rust or Python version of the package (MSRV, minimum Rust version, requires-python)",   # v4
    "dependency": "which packages the package depends on, or the version requirement of one named dependency (not how many there are)",
    "feature": "a named feature flag of the package",
    "dependency_count": "how many dependencies the package has (a number)",
    "min_runtime_at_least": "whether the minimum supported Rust or Python version is at least a given version (a yes/no threshold question)",
    "internal_owner": "which team owns or maintains the package",
    "advisory_draft": "a pending security advisory draft of the package",
}
# dev wording v4 (rigid_dev_smoke, v3): v3 lost the comparison option through an inline comment (6 options); small models sent plain
# lookups ("...의 마이너 버전은 몇인가요?", "What does the advisory draft say?") to "anything else" or "opinion" -> the lookup option names
# the stored properties.
REQUEST_TYPES = [("single", "a question about stored metadata of one package: its version, license, Rust edition, minimum Rust or Python "
                            "version, dependencies or their number, features, owning team or advisory draft (including yes/no questions about these)"),
                 ("comparison", "a comparison of two or more packages"),
                 ("aggregate", "a ranking, total or count over many packages"), ("reason", "the reason why something is so"),
                 ("history", "a change over time or an earlier value"), ("judgment", "an opinion, recommendation or safety judgment"),
                 ("other", "anything else")]
KEY_QUESTION = {   # dev wording v3: v2 "Which key does it ask for?" made the 4B pick a named dependency for an all-dependencies question
    "dependency": "The question asks about the dependencies of {p}. Does it name one dependency? Choose that dependency, or the first option "
                  "if it asks about all dependencies.",
    "feature": "The question asks about a feature flag of {p}. Which feature does it name?",
    "min_runtime_at_least": "The question asks whether the minimum supported version of {p} is at least some version. Which version does "
                            "it name?",
}
SYSTEM = ("You help a package-metadata service understand a developer's question. You will be asked one multiple-choice question about it. "
          "Answer with the letter of one option only.")
TOKEN = re.compile(r"[a-z0-9][a-z0-9_.-]*")


def prompt_texts():
    return {"P-J-system": SYSTEM, "P-J-items": json.dumps({"metric": METRIC_TEXT, "request_type": REQUEST_TYPES,
                                                            "key_question": KEY_QUESTION,
                                                            "templates": [_prefix("{q}"), _item_text("{question}", ["{option}"])]})}


def _prefix(request):
    return f"Developer's question: {request}\n\n"


def _item_text(question, options):
    return question + "\nOptions:\n" + "\n".join(f"{LABELS[i]}. {o}" for i, o in enumerate(options)) + "\nAnswer with one letter."


def visible_facts(source, role):
    return [f for f in source["facts"] if P.TABLE[role][f["visibility"]] == "ALLOW"]


def edit_distance(a, b, cap=3):
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def entity_options(request, source, role):
    """(exact, near) visible entity names; exact = validator grounding of any spelling variant."""
    text = request.lower()
    ents = sorted({f["entity"] for f in visible_facts(source, role)})
    exact = [e for e in ents if any(grounded(text, v) for v in name_variants(e))]
    tokens = set(TOKEN.findall(text))
    near = []
    for e in ents:
        if e in exact:
            continue
        d = min(edit_distance(v, t) for v in name_variants(e) for t in tokens) if tokens else 99
        if d <= 2:
            near.append((d, e))
    return exact, [e for _, e in sorted(near)[:2]]


def key_options(request, source, role, entity, metric):
    text = request.lower()
    keys = sorted({f["key"] for f in visible_facts(source, role) if f["entity"] == entity and f["metric"] == metric and f["key"]})
    first = [k for k in keys if grounded(text, k.lower())]
    rest = [k for k in keys if k not in first]
    shown = (first + rest)[:MAX_KEYS]
    return shown, len(keys) > MAX_KEYS


def label_probs(response, n):
    """Renormalised probabilities of the first n labels from the first output token's top_logprobs; also the raw label mass."""
    lp = {}
    tops = (response.get("logprobs") or [{}])[0].get("top_logprobs") or []
    for t in tops:
        tok = t.get("token", "").strip()
        if tok in LABELS[:n]:
            lp[tok] = max(lp.get(tok, -1e9), t["logprob"])
    raw = {l: math.exp(lp[l]) for l in LABELS[:n] if l in lp}
    mass = sum(raw.values())
    probs = [raw.get(l, 0.0) / mass if mass > 0 else 0.0 for l in LABELS[:n]]
    return probs, mass, [l for l in LABELS[:n] if l not in lp]


def run_pj(item, base, call):
    """All P-J calls for one sentence; returns the recorded scores (decisions are made offline by `decide`)."""
    request, source, role, cid = item["request"], base["source"], base["role"], item["nl_id"]
    calls, scored = [], {}
    extra = {"logprobs": True, "top_logprobs": 20}

    def score(name, question, options):
        user = _prefix(request) + _item_text(question, options)
        content, response, meta = call(cid, "P-J", name, SYSTEM, user, 1, None, extra, False)
        calls.append(meta)
        probs, mass, missing = label_probs(response, len(options))
        scored[name] = {"options": options, "probs": probs, "label_mass": mass, "missing": missing, "content": content}
        return probs

    score("request_type", "What kind of question is this?", [d for _, d in REQUEST_TYPES])
    exact, near = entity_options(request, source, role)
    text = request.lower()
    ent_opts = [next((v for v in sorted(name_variants(e)) if grounded(text, v)), e.lower()) for e in exact] + [e.lower() for e in near]
    if ent_opts:
        score("entity", "Which package does the question ask about? Choose NONE only if it asks about none of these packages.",
              ent_opts + ["NONE of these packages"])
    else:
        scored["entity"] = {"options": ["NONE of these packages"], "probs": [1.0], "label_mass": None, "missing": [], "no_call": True}
    for m, text in METRIC_TEXT.items():
        score(f"metric:{m}", f"Does the question ask for {text}?", ["yes", "no"])
    ent = scored["entity"]
    best_e = max(range(len(ent["probs"])), key=lambda i: ent["probs"][i])
    entity = (exact + near)[best_e] if best_e < len(ent["options"]) - 1 else None
    keys_truncated = {}
    if entity:
        for m in METRIC_TEXT:
            keyed = m in ("dependency", "feature", "min_runtime_at_least")
            if keyed and scored[f"metric:{m}"]["probs"][0] > 0.5:
                keys, trunc = key_options(request, source, role, entity, m)
                keys_truncated[m] = trunc
                opts = (["* (all dependencies; the question names no single dependency)"] if m == "dependency" else []) + keys + ["NONE of these"]
                score(f"key:{m}", KEY_QUESTION[m].format(p=entity.lower()), opts)
    return {"proposals": None, "scores": scored, "entity_options": {"exact": exact, "near": near}, "keys_truncated": keys_truncated,
            "format_failure": False, "calls": calls}


def _confident(probs, tau, delta):
    s = sorted(probs, reverse=True) + [0.0]
    return s[0] >= tau and s[0] - s[1] >= delta


def decide(record, tau, delta):
    """Offline decision from recorded scores -> (proposals, abstain reason or None)."""
    sc = record["scores"]
    rt = sc["request_type"]
    if not _confident(rt["probs"], tau, delta):
        return [], "ABSTAIN_REQUEST_TYPE_UNSURE"
    if max(range(len(rt["probs"])), key=lambda i: rt["probs"][i]) != 0:
        return [], "CLARIFY_REQUEST_TYPE"
    ent = sc["entity"]
    ie = max(range(len(ent["probs"])), key=lambda i: ent["probs"][i])
    if ie == len(ent["options"]) - 1:
        return [], "ABSTAIN_ENTITY_NONE"
    if not _confident(ent["probs"], tau, delta):
        return [], "ABSTAIN_ENTITY_UNSURE"
    entity = ent["options"][ie]          # display form; query_from normalises it to the entity id
    yes = []
    for m in METRIC_TEXT:
        p = sc[f"metric:{m}"]["probs"]
        if not _confident(p, tau, delta):
            return [], "ABSTAIN_METRIC_UNSURE"
        if p[0] > p[1]:
            yes.append(m)
    if not yes:
        return [], "ABSTAIN_NO_METRIC"
    if len(yes) > 3:
        return [], "ABSTAIN_TOO_MANY_METRICS"
    proposals = []
    for m in yes:
        k = sc.get(f"key:{m}")
        if k is None:
            if m in ("dependency", "feature", "min_runtime_at_least"):
                return [], "ABSTAIN_KEY_MISSING"
            proposals.append([entity, m, "-"])
            continue
        ik = max(range(len(k["probs"])), key=lambda i: k["probs"][i])
        if ik == len(k["options"]) - 1:
            return [], "ABSTAIN_KEY_NONE"
        if not _confident(k["probs"], tau, delta):
            return [], "ABSTAIN_KEY_UNSURE"
        key = "*" if k["options"][ik].startswith("* (") else k["options"][ik]
        proposals.append([entity, m, key])
    return proposals, None


def option_miss(record, base):
    """R9: the reference entity (or key) was not among the options the code built."""
    q = base["query"]
    ents = [e.upper() for e in record["entity_options"]["exact"] + record["entity_options"]["near"]]
    if q["entity"] not in ents:
        return "entity"
    k = record["scores"].get(f"key:{q['metric']}")
    if q["key"] not in (None, "*") and k is not None and q["key"] not in k["options"]:
        return "key"
    return None
