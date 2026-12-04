"""Task 130 paths and shared helpers (stage125-129 are imported, never modified)."""
from ..stage126.common import ROOT, TASK as TASK126, read_jsonl, sha, utc, write_json
from ..stage125.common import TASK as TASK125
from ..stage127.common127 import TASK as TASK127
from ..stage128.common128 import TASK as TASK128
from ..stage129.common129 import TASK as TASK129

TASK = ROOT / "projects/uir_base/results/130_electronics_template_main_2026_12_05"
PAPERS = ROOT / "projects/uir_base/papers"
MODELS = ("qwen3-4b", "ministral-14b", "qwen3.8-27b")
SHORT = {"qwen3-4b": "4B", "ministral-14b": "14B", "qwen3.8-27b": "27B"}

__all__ = ["ROOT", "TASK", "TASK125", "TASK126", "TASK127", "TASK128", "TASK129", "PAPERS", "MODELS", "SHORT",
           "read_jsonl", "sha", "utc", "write_json"]
