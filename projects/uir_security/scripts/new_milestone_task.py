#!/usr/bin/env python3
"""Create a new local-only milestone task directory under projects/uir_security/results/."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT.parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_id", help="New task identifier (e.g. 206_hete_v4_6)")
    parser.add_argument(
        "--summary",
        default="Local milestone task workspace created via uir_security task helper.",
        help="Short task description recorded in the starter README.md.",
    )
    args = parser.parse_args()

    src_dir = str(ROOT / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    from uir_common.paths import create_task

    task_dir = create_task("uir_security", args.task_id, ROOT)
    readme = task_dir / "README.md"
    readme.write_text(
        f"# {args.task_id}\n\n"
        f"- **Project**: `uir_security`\n"
        f"- **Status**: `LOCAL_ONLY_DRAFT`\n"
        f"- **Summary**: {args.summary}\n\n"
        "See [project README](../../README.md) and [environment](../../ENVIRONMENT.md).\n",
        encoding="utf-8",
        newline="\n",
    )
    print(task_dir)


if __name__ == "__main__":
    main()
