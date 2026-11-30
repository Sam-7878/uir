"""Task 127 paths and shared helpers. stage126 is imported, never modified."""
from ..stage126.common import ROOT, TASK as TASK126, read_jsonl, sha, sha_text, utc, write_json

TASK = ROOT / "projects/uir_base/results/127_electronics_nl_main_run_2026_12_01"
STAGE126 = ROOT / "projects/uir_base/electronics_research/stage126"

__all__ = ["ROOT", "TASK", "TASK126", "STAGE126", "read_jsonl", "sha", "sha_text", "utc", "write_json"]
