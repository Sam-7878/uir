# `uir_security` Project Scripts

Project-owned entry points for verifying portal integrity, auditing milestone deliveries, and scaffolding new local-only milestone task workspaces.

Run from the UIR repository root on Ubuntu WSL2 using the shared `.venv_cuda` environment documented in [ENVIRONMENT.md](../ENVIRONMENT.md):

```bash
# Portal integrity, shared-core boundary, and deterministic contract smoke
/mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/verify_project.py --mode verify

# Milestone delivery manifest verification (V4.4, V4.3, V3.2, and V4.2 status)
/mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/verify_project.py --mode deliveries

# Project directory, evaluation module, and Tier 1/Tier 2 inventory
/mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/verify_project.py --mode status

# Scaffold a new local-only milestone directory under results/<task_id>/
/mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/new_milestone_task.py <task_id> --summary "Milestone description"
```
