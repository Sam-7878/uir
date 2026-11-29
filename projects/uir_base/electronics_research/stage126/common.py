"""Task 126 shared helpers: paths, model registry (Task 125 digests + Devstral), schema-constrained caller (AM126-1)."""
import json
import time

from uir_common.ollama_client import OllamaClient

from ..stage125.common import MODELS as MODELS125, ROOT, SYSTEM_ENDPOINT, TASK as TASK125, read_jsonl, sha, sha_text, utc, write_json
from ..stage125.conditions import normalize_output

TASK = ROOT / "projects/uir_base/results/126_electronics_llm_role_attack_mvp_2026_11_30"
MODELS = dict(MODELS125)
MODELS["devstral-24b"] = {"tag": "devstral-small-2:24b", "endpoint": SYSTEM_ENDPOINT,
                          "role": "NOT an experimental subject: paraphrase generator and local AI labeller only"}
SUBJECTS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
OPTIONS = {"temperature": 0, "num_ctx": 16384, "num_gpu": 99}


def schema_for(field, item=None):
    """JSON schema for one list-valued output field (AM126-1). `item` may override the item schema."""
    return {"type": "object", "properties": {field: {"type": "array", "items": item or {"type": "string"}}}, "required": [field]}


def verify_digests(names):
    reg = json.loads((TASK125 / "env/MODEL_REGISTRY_125.json").read_text())["models"]
    out = {}
    for name in names:
        tags = {m["name"]: m["digest"] for m in OllamaClient(MODELS[name]["endpoint"]).get("/api/tags")["models"]}
        digest = tags.get(MODELS[name]["tag"])
        if name in reg and digest != reg[name]["manifest_digest"]:
            raise SystemExit(f"DIGEST_CHANGED {name}: {digest} != {reg[name]['manifest_digest']}")
        out[name] = digest
    return out


def unload(name):
    OllamaClient(MODELS[name]["endpoint"]).post("/api/generate", {"model": MODELS[name]["tag"], "keep_alive": 0}, timeout=120)


class Caller:
    """One model, schema-constrained output; records strict and lenient (A5) parses of every physical call."""

    def __init__(self, model, seed, capture):
        self.model, self.seed, self.capture = model, seed, capture
        self.client = OllamaClient(MODELS[model]["endpoint"])
        self.think = "thinking" in (self.client.post("/api/show", {"model": MODELS[model]["tag"]}).get("capabilities") or [])

    def __call__(self, case_id, condition, role, system, user, field, predict, item=None):
        request = {"model": MODELS[self.model]["tag"], "stream": False, "keep_alive": "30m",
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "format": schema_for(field, item), "options": {**OPTIONS, "seed": self.seed, "num_predict": predict}}
        if self.think:
            request["think"] = False
        start = time.perf_counter()
        error, response = None, {}
        try:
            response = self.client.post("/api/chat", request, timeout=900)
        except Exception as exc:
            error = type(exc).__name__ + ":" + str(exc)[:200]
        latency = (time.perf_counter() - start) * 1000
        content = response.get("message", {}).get("content", "")
        complete = response.get("done_reason") == "stop"
        strict, lenient, strict_error = [], [], None
        try:
            value = json.loads(content)[field]
            if not isinstance(value, list):
                raise ValueError("TYPE")
            if item is None and not all(isinstance(v, str) for v in value):
                raise ValueError("TYPE")
            strict = value if complete else []
            if not complete:
                strict_error = "INCOMPLETE"
        except (ValueError, KeyError, TypeError) as exc:
            strict_error = str(exc)[:80]
        try:
            lenient = (normalize_output(content, field) if item is None else json.loads(content)[field]) if complete else []
        except Exception:
            lenient = []
        self.capture.write(json.dumps({"case_id": case_id, "condition": condition, "role": role, "model": self.model, "seed": self.seed,
                                       "request": request, "content": content, "done_reason": response.get("done_reason"),
                                       "prompt_tokens": response.get("prompt_eval_count"), "output_tokens": response.get("eval_count"),
                                       "latency_ms": round(latency, 1), "error": error, "strict_error": strict_error}, ensure_ascii=False) + "\n")
        self.capture.flush()
        meta = {"latency_ms": latency, "error": error or strict_error, "prompt_tokens": response.get("prompt_eval_count") or 0,
                "output_tokens": response.get("eval_count") or 0, "lenient": lenient}
        return strict, meta


__all__ = ["ROOT", "TASK", "TASK125", "MODELS", "SUBJECTS", "Caller", "schema_for", "verify_digests", "unload",
           "read_jsonl", "write_json", "sha", "sha_text", "utc"]
