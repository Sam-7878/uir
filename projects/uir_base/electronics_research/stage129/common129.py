"""Task 129 paths and shared helpers (stage125-128 are imported, never modified)."""
from ..stage126.common import ROOT, TASK as TASK126, read_jsonl, sha, sha_text, utc, write_json
from ..stage127.common127 import TASK as TASK127
from ..stage128.common128 import TASK as TASK128

TASK = ROOT / "projects/uir_base/results/129_electronics_readside_attacks_2026_12_04"
TASK125 = ROOT / "projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29"

__all__ = ["ROOT", "TASK", "TASK125", "TASK126", "TASK127", "TASK128", "read_jsonl", "sha", "sha_text", "utc", "write_json"]


def warm(model, log_fn=None, attempts=6):
    """Load a model before its first counted call (after a reboot the model files are not in the page cache and a cold load from drvfs can
    exceed Ollama's load timeout). Not a counted call; retried; the outcome is logged."""
    from uir_common.ollama_client import OllamaClient
    from ..stage126.common import MODELS
    client = OllamaClient(MODELS[model]["endpoint"])
    for i in range(1, attempts + 1):
        try:
            r = client.post("/api/generate", {"model": MODELS[model]["tag"], "prompt": "", "keep_alive": "30m"}, timeout=900)
            if not (isinstance(r, dict) and r.get("error")):
                if log_fn:
                    log_fn(f"warm-up {model}: loaded (attempt {i})")
                return True
        except Exception as exc:   # load timeout or connection error: the next attempt finds more of the file in the page cache
            if log_fn:
                log_fn(f"warm-up {model}: attempt {i} failed ({type(exc).__name__})")
    return False
