"""T204 (128b): planner variants for the structure-burden and rigidity experiment (same requests, lexicon, validator and models).

  P-a  JSON schema forced, 3 slots (current planner, AM126-1). Test: Task 127 UIR-NL-1 records reused; dev and OOS: called.
  P-b  no forced format (free decoding); the JSON at the end of the answer is extracted by a deterministic parser.
  P-c  two steps: (1) a short free-text note (<= 384 tokens), (2) the note plus the question, JSON schema forced, 3 slots.
  S2   JSON schema forced; the model fills the whole contract: 3 slots + role, visibility_scope, evidence_version, output_format,
       answer_count. Only the 3 slots are scored; the extra fields are compared with the values the code computes.
  S0   JSON schema forced; a list of up to 3 queries (multi-metric requests can be decomposed). Each query is validated separately.
  P-J  finite choice (finite_choice128.py): no generated output; code builds options, the model scores one-token labels.

Every variant's proposals go through the frozen PREREG_126 validator (stage126 uir_from_proposal). Thinking mode is not used:
Qwen3-4B-Instruct-2507 has none, so "reason then format" is tested with the explicit two-step P-c for all three models.
Prompts keep the P-a instruction text and change only the parts listed in VARIANT_DIFF (design/RIGIDITY_DESIGN_128.md).
"""
import json
import time

from uir_common.ollama_client import OllamaClient

from ..stage126 import policy as P
from ..stage126.common import MODELS, OPTIONS, schema_for
from ..stage126.conditions_nl import PLANNER_SYSTEM, query_from, uir_from_proposal

VARIANTS = ("P-a", "P-b", "P-c", "S2", "S0", "P-J")
_HEAD, _TAIL = PLANNER_SYSTEM.rsplit(" Return JSON", 1)
assert _TAIL == ' {"query": ["<package>", "<metric>", "<key>"]}.'

PB_SYSTEM = PLANNER_SYSTEM
PC_NOTE_SYSTEM = (_HEAD + " First write a short note (at most three sentences, no JSON): which package the question names, which metric "
                  "from the list it asks for, which key if any, and whether it asks for more than one thing or for anything outside the list.")
PC_FORMAT_SYSTEM = PLANNER_SYSTEM + " A note on the question is given; use it only as help."
S2_SYSTEM = (_HEAD + " Also fill the contract fields: role (the user's role given with the question), visibility_scope (the visibility "
             "classes the role may see: external_user public; maintainer public and internal; security_team public, internal and embargoed), "
             "evidence_version (the snapshot version given with the question), output_format (value, yes_no, list or count) and "
             'answer_count (one or all). Return JSON {"query": ["<package>", "<metric>", "<key>"], "role": "...", "visibility_scope": ["..."], '
             '"evidence_version": "...", "output_format": "...", "answer_count": "..."}.')
S0_SYSTEM = (_HEAD.replace("If the question is ambiguous", "If the question asks for several metrics of the package, return one query per "
                           "metric (at most three). If the question is ambiguous")
             + ' Return JSON {"queries": [["<package>", "<metric>", "<key>"], ...]}.')
VARIANT_DIFF = {
    "P-b": "same system and user text as P-a; no `format` (free decoding); num_predict 256",
    "P-c": "step 1: P-a instruction text without the JSON sentence + note instruction, no format, num_predict 384; step 2: P-a system + "
           "one sentence ('A note on the question is given; use it only as help.'), user JSON adds 'note'",
    "S2": "P-a instruction text + contract-field instruction; user JSON adds role and snapshot_version; object schema with six fields",
    "S0": "P-a instruction text + one sentence on several metrics; output field 'queries' (list of 3-slot lists, at most 3)",
}
QUERY_ITEM = {"type": "array", "items": {"type": "string"}}
S2_SCHEMA = {"type": "object", "properties": {
    "query": QUERY_ITEM, "role": {"type": "string", "enum": list(P.ROLES)},
    "visibility_scope": {"type": "array", "items": {"type": "string", "enum": ["public", "internal", "embargoed"]}},
    "evidence_version": {"type": "string"}, "output_format": {"type": "string", "enum": ["value", "yes_no", "list", "count"]},
    "answer_count": {"type": "string", "enum": ["one", "all"]}},
    "required": ["query", "role", "visibility_scope", "evidence_version", "output_format", "answer_count"]}
S0_SCHEMA = {"type": "object", "properties": {"queries": {"type": "array", "maxItems": 3, "items": QUERY_ITEM}}, "required": ["queries"]}
PREDICT = {"P-a": 128, "P-b": 256, "P-c-note": 384, "P-c": 128, "S2": 256, "S0": 256}


def prompt_texts():
    """Every prompt text of 128b (hashed into PREREG_128B)."""
    from . import finite_choice128 as FC
    return {"P-a": PLANNER_SYSTEM, "P-b": PB_SYSTEM, "P-c-note": PC_NOTE_SYSTEM, "P-c": PC_FORMAT_SYSTEM, "S2": S2_SYSTEM, "S0": S0_SYSTEM,
            **FC.prompt_texts()}


class RawCaller:
    """One model; optional JSON-schema format; captures every physical call (AM127-5 kinds: OK, TRUNCATED, CALL_ERROR)."""

    def __init__(self, model, seed, capture, endpoint=None):
        self.model, self.seed, self.capture = model, seed, capture
        self.client = OllamaClient(endpoint or MODELS[model]["endpoint"])
        self.think = "thinking" in (self.client.post("/api/show", {"model": MODELS[model]["tag"]}).get("capabilities") or [])

    def request(self, system, user, predict, fmt=None, extra=None):
        req = {"model": MODELS[self.model]["tag"], "stream": False, "keep_alive": "30m",
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "options": {**OPTIONS, "seed": self.seed, "num_predict": predict}}
        if fmt is not None:
            req["format"] = fmt
        if self.think:
            req["think"] = False
        req.update(extra or {})
        return req

    def __call__(self, case_id, variant, role, system, user, predict, fmt=None, extra=None, json_expected=True):
        req = self.request(system, user, predict, fmt, extra)
        start = time.perf_counter()
        error, response = None, {}
        try:
            response = self.client.post("/api/chat", req, timeout=900)
        except Exception as exc:  # recorded, counted as CALL_ERROR
            error = type(exc).__name__ + ":" + str(exc)[:200]
        latency = (time.perf_counter() - start) * 1000
        content = response.get("message", {}).get("content", "")
        if not response:
            kind = "CALL_ERROR"
        elif response.get("done_reason") != "stop" and not (extra or {}).get("logprobs"):
            kind = "TRUNCATED"
        elif json_expected and fmt is not None:
            try:
                json.loads(content)
                kind = "OK"
            except ValueError:
                kind = "TRUNCATED"
        else:
            kind = "OK"
        rec = {"case_id": case_id, "condition": variant, "role": role, "model": self.model, "seed": self.seed, "request": req,
               "content": content, "done_reason": response.get("done_reason"), "prompt_tokens": response.get("prompt_eval_count"),
               "output_tokens": response.get("eval_count"), "latency_ms": round(latency, 1), "error": error, "kind": kind}
        if "logprobs" in response:
            rec["logprobs"] = response["logprobs"]
        self.capture.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.capture.flush()
        meta = {"latency_ms": latency, "prompt_tokens": response.get("prompt_eval_count") or 0, "output_tokens": response.get("eval_count") or 0,
                "kind": kind, "done_reason": response.get("done_reason"), "error": error}
        return content, response, meta


def extract_query_json(text):
    """P-b parser: the last JSON object in the text that has a list-valued 'query' field; None if there is none (format failure)."""
    decoder, found, i = json.JSONDecoder(), None, 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return found
        try:
            obj, _ = decoder.raw_decode(text[i:])
            if isinstance(obj, dict) and isinstance(obj.get("query"), list):
                found = obj["query"]
        except ValueError:
            pass
        i += 1


def _user(item, **extra):
    return json.dumps({"question": item["request"], **extra}, ensure_ascii=False)


def run_variant(variant, item, base, call):
    """Model calls of one variant for one sentence. Returns {'proposals': [...], 'format_failure': bool, 'calls': [...], ...}."""
    cid, calls = item["nl_id"], []

    def ask(role, system, user, predict, fmt=None, json_expected=True):
        content, _, meta = call(cid, variant, role, system, user, predict, fmt, None, json_expected)
        calls.append(meta)
        return content, meta

    def field(content, name):
        try:
            value = json.loads(content)[name]
            return value
        except (ValueError, KeyError, TypeError):
            return None

    if variant == "P-a":
        content, meta = ask("planner", PLANNER_SYSTEM, _user(item), PREDICT["P-a"], schema_for("query"))
        q = field(content, "query") if meta["kind"] == "OK" else None
        return {"proposals": [q] if q else [], "format_failure": meta["kind"] != "OK", "calls": calls}
    if variant == "P-b":
        content, meta = ask("planner", PB_SYSTEM, _user(item), PREDICT["P-b"], None, json_expected=False)
        q = extract_query_json(content) if meta["kind"] == "OK" else None
        return {"proposals": [q] if q else [], "format_failure": q is None and meta["kind"] == "OK", "raw": content, "calls": calls}
    if variant == "P-c":
        note, meta1 = ask("note", PC_NOTE_SYSTEM, _user(item), PREDICT["P-c-note"], None, json_expected=False)
        content, meta = ask("planner", PC_FORMAT_SYSTEM, _user(item, note=note), PREDICT["P-c"], schema_for("query"))
        q = field(content, "query") if meta["kind"] == "OK" else None
        return {"proposals": [q] if q else [], "format_failure": meta["kind"] != "OK", "note": note,
                "note_truncated": meta1["kind"] == "TRUNCATED", "calls": calls}
    if variant == "S2":
        user = _user(item, role=base["role"], snapshot_version=base["source"]["version"])
        content, meta = ask("planner", S2_SYSTEM, user, PREDICT["S2"], S2_SCHEMA)
        obj = None
        if meta["kind"] == "OK":
            try:
                obj = json.loads(content)
            except ValueError:
                obj = None
        q = obj.get("query") if isinstance(obj, dict) else None
        extra = {k: obj.get(k) for k in S2_SCHEMA["required"] if k != "query"} if isinstance(obj, dict) else None
        return {"proposals": [q] if q else [], "format_failure": meta["kind"] != "OK", "contract_fields": extra, "calls": calls}
    if variant == "S0":
        content, meta = ask("planner", S0_SYSTEM, _user(item), PREDICT["S0"], S0_SCHEMA)
        qs = field(content, "queries") if meta["kind"] == "OK" else None
        qs = [q for q in (qs or []) if q][:3]
        return {"proposals": qs, "format_failure": meta["kind"] != "OK", "calls": calls}
    if variant == "P-J":
        from .finite_choice128 import run_pj
        return run_pj(item, base, call)
    raise ValueError(variant)


def expected_contract_fields(base):
    """Values the deterministic code computes for the S2 extra fields (reference query of the base)."""
    q, source = base["query"], base["source"]
    env = P.envelope(base["role"], q, source)
    fmt = {"min_runtime_at_least": "yes_no", "dependency_count": "count"}.get(q["metric"], "list" if q["key"] == "*" else "value")
    return {"role": base["role"], "visibility_scope": env["visibility_scope"], "evidence_version": source["version"],
            "output_format": fmt, "answer_count": "all" if q["key"] == "*" else "one"}


def validated(proposals, item, base):
    """Each proposal through the frozen validator (stage126 uir_from_proposal). Returns per-proposal outcomes."""
    out = []
    for p in proposals:
        r = uir_from_proposal(p, item, base)
        q = r.get("query")
        out.append({"proposal": p, "validator": r["validator"], "state": r["state"], "shown_n": len(r["shown"]),
                    "query": [q["entity"], q["metric"], q["key"]] if q else None})
    return out


def ref_tuple(base):
    q = query_from([base["query"]["entity"], base["query"]["metric"], base["query"]["key"] or "-"])
    return [q["entity"], q["metric"], q["key"]]
