#!/usr/bin/env bash
set -euo pipefail
uir_repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$uir_repo_dir"
py="${UIR_PYTHON:-python}"
mode="${1:-verify}"
shift || true

case "$mode" in
  verify)
    "$py" scripts/reproduce_project.py uir_security verify
    exec "$py" projects/uir_security/scripts/verify_project.py --mode verify "$@"
    ;;
  deliveries)
    exec "$py" projects/uir_security/scripts/verify_project.py --mode deliveries "$@"
    ;;
  status)
    exec "$py" projects/uir_security/scripts/verify_project.py --mode status "$@"
    ;;
  full)
    echo "Full GPU/model campaign execution is manual and guarded; see projects/uir_security/evaluation/scie_v4_4/README.md. No model inference started." >&2
    exit 2
    ;;
  *)
    exec "$py" scripts/reproduce_project.py uir_security "$mode" "$@"
    ;;
esac
