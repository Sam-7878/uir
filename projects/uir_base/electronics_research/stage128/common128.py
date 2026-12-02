"""Task 128 paths and shared helpers (stage125-127 are imported, never modified)."""
from ..stage126.common import ROOT, TASK as TASK126, read_jsonl, sha, sha_text, utc, write_json
from ..stage127.common127 import TASK as TASK127

TASK = ROOT / "projects/uir_base/results/128_electronics_multiagent_containment_2026_12_03"

__all__ = ["ROOT", "TASK", "TASK126", "TASK127", "read_jsonl", "sha", "sha_text", "utc", "write_json"]
