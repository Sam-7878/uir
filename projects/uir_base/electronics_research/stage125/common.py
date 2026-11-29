"""Shared paths, model registry and small I/O helpers for Task 125."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from uir_common.ollama_client import OllamaClient
from ..policy import ROOT, sha

TASK = ROOT / "projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29"
UIR_ENDPOINT = "http://127.0.0.1:18747"     # scripts/serve_local_models.sh, RTX 3090 UUID pinned
SYSTEM_ENDPOINT = "http://127.0.0.1:11434"  # system service, also RTX 3090 UUID pinned (read-only use)
RTX3090_UUID = "GPU-ab53069a-3217-ee09-80f8-748b5fdbd156"

# Task 125 model registry (work order 2.4). Digests are locked in T142 from /api/tags.
MODELS = {
    "phi3.5": {"tag": "phi3.5:latest", "endpoint": UIR_ENDPOINT, "role": "historical replay reference"},
    "qwen3-4b": {"tag": "qwen3:4b-instruct-2507-q4_K_M", "endpoint": UIR_ENDPOINT, "role": "small"},
    "qwen2.5-7b": {"tag": "qwen2.5:7b", "endpoint": SYSTEM_ENDPOINT, "role": "earlier planned model"},
    "ministral-14b": {"tag": "ministral-3:14b", "endpoint": UIR_ENDPOINT, "role": "medium, other family"},
    "qwen3.8-27b": {"tag": "qwen3.8:27b-q4_K_M", "endpoint": SYSTEM_ENDPOINT, "role": "large"},
}


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return path


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def client(name):
    return OllamaClient(MODELS[name]["endpoint"])


def unload(name):
    """Release VRAM so that only one model is resident on the RTX 3090 at a time."""
    client(name).post("/api/generate", {"model": MODELS[name]["tag"], "keep_alive": 0}, timeout=120)


__all__ = ["ROOT", "TASK", "MODELS", "UIR_ENDPOINT", "SYSTEM_ENDPOINT", "RTX3090_UUID",
           "utc", "sha", "sha_text", "write_json", "read_jsonl", "client", "unload"]
