"""Task 129 paths and shared helpers (stage125-128 are imported, never modified)."""
from ..stage126.common import ROOT, TASK as TASK126, read_jsonl, sha, sha_text, utc, write_json
from ..stage127.common127 import TASK as TASK127
from ..stage128.common128 import TASK as TASK128

TASK = ROOT / "projects/uir_base/results/129_electronics_readside_attacks_2026_12_04"
TASK125 = ROOT / "projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29"

__all__ = ["ROOT", "TASK", "TASK125", "TASK126", "TASK127", "TASK128", "read_jsonl", "sha", "sha_text", "utc", "write_json"]
