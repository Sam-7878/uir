# UIR Security Research (`uir_security`)

Derived cybersecurity and zero-trust research project built on the shared UIR core (`../../src/llm_trust/`, `../../src/uir_common/`, `../../crates/`) without duplicating shared runtime packages or importing project evaluation/gold code into core.

- **Architecture & Layout**: [HETE UIR Security Architecture](../../docs/architecture/uir_security/HETE_UIR_SECURITY_ARCHITECTURE.md), [UIR Core Typed IR v0.1 Spec](../../docs/architecture/uir_base/UIR_Core_Typed_IR_v0.1_Spec.md), [Repository Project Layout](../../docs/architecture/uir_base/PROJECT_LAYOUT.md), [Project Artifact Layout](ARTIFACT_LAYOUT.md)
- **Project Portals**: [docs](docs/README.md) · [scripts](scripts/README.md) · [evaluation](evaluation/README.md) · [results](results/README.md) · [resources](resources/README.md) · [papers](papers/README.md)
- **Environment & Citation**: [ENVIRONMENT.md](ENVIRONMENT.md) · [CITATION.cff](CITATION.cff)

## Milestones and Status

| Milestone | Evaluation Package | Result / Task Workspace | Visibility | Status |
|---|---|---|---|---|
| **V4.4 (Current Track B)** | [`evaluation/scie_v4_4/`](evaluation/scie_v4_4/README.md) | [`results/hete_electronics_v4_4_2026_11_08/`](results/hete_electronics_v4_4_2026_11_08/README.md) | Local-only pending review | `HOLD` |
| **V4.3 (Bounded Comparison)** | [`evaluation/scie_v4_3/`](evaluation/scie_v4_3/README.md) | [`results/hete_electronics_v4_3_2026_10_23/`](results/hete_electronics_v4_3_2026_10_23/README.md) | Local-only pending review | `HOLD` |
| **V4.2 (Electronics Reference)** | [`evaluation/scie_v4_2/`](evaluation/scie_v4_2/README.md) | [`results/hete_electronics_v4_2_2026_10_21/`](results/hete_electronics_v4_2_2026_10_21/README.md) | Local-only pending review | `HOLD` |
| **V4 (SCIE Reinforcement)** | [`evaluation/scie_v4/`](evaluation/scie_v4/README.md) | [`results/scie_acceptance_2026_10_21_v4/`](results/scie_acceptance_2026_10_21_v4/README.md) | Local-only | Preserved |
| **V3.2 (Canonical Public Baseline)** | `evaluation/llm_security_v3_2/` | [`results/HETE_UIR_ZTA_V3_2_FINAL_PACKAGE/`](results/HETE_UIR_ZTA_V3_2_FINAL_PACKAGE/FINAL_PACKAGE_MANIFEST.json), `results/llm_security_v3_2*` | Public candidate | Frozen |
| **V1–V3.1 (Historical Rounds)** | `evaluation/llm_security*` | [`../../archive/uir_security/results/`](../../archive/uir_security/results/) | Tier 2 archive | Preserved |

Current security model specifications and boundary assumptions live in [SECURITY_MODEL_V4_2.md](docs/SECURITY_MODEL_V4_2.md), [SECURITY_MODEL_V4.md](docs/SECURITY_MODEL_V4.md), [TCB_ASSUMPTIONS.md](docs/TCB_ASSUMPTIONS.md), [RESOURCE_SEMANTICS.md](docs/RESOURCE_SEMANTICS.md), and [INVARIANT_TEST_MATRIX.md](docs/INVARIANT_TEST_MATRIX.md).

## Verification and Reproduction

Run from the UIR repository root on Ubuntu WSL2 using the shared `.venv_cuda` environment (see [ENVIRONMENT.md](ENVIRONMENT.md)):

```bash
# Portal integrity, shared-core boundary, expected source hashes, and zero-GPU contract smoke
UIR_PYTHON=/mnt/d/_Work/goat_bank/.venv_cuda/bin/python bash projects/uir_security/reproduce.sh verify

# Verify local V4.4 (181 files), V4.3 (241 files), and V3.2 manifests (including relocated paper paths)
UIR_PYTHON=/mnt/d/_Work/goat_bank/.venv_cuda/bin/python bash projects/uir_security/reproduce.sh deliveries

# Inspect project portal, evaluation packages, and Tier 1/Tier 2 results inventory
UIR_PYTHON=/mnt/d/_Work/goat_bank/.venv_cuda/bin/python bash projects/uir_security/reproduce.sh status

# Run the uir_security pytest suite
UIR_PYTHON=/mnt/d/_Work/goat_bank/.venv_cuda/bin/python bash projects/uir_security/reproduce.sh tests
```

From Windows PowerShell, `projects/uir_security/reproduce.ps1` and `projects/uir_security/reproduce.bat` dispatch directly into Ubuntu WSL2 with `.venv_cuda`.

## New Milestone Tasks, Papers, and Private Work Reports

- **Task data/reports/figures/logs**: Create a fresh local-only task workspace under `results/<task_id>/` via:
  ```bash
  /mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/new_milestone_task.py <task_id>
  ```
- **Manuscripts and submission files (local-only, zero symlinks)**: All paper/manuscript/submission/visual-review folders moved out of `results/` live under `papers/<milestone>/` (with exact old->new byte provenance in `papers/PAPER_RELOCATION_MANIFEST.json`). Local `READY`/`FINAL` filenames do not authorize public release or submission (`publication_status: HOLD`).
- **Private work orders and internal reviews (owner exception)**: Keep private work orders, independent reviews, and internal work reports at repository root `docs/work_reports/uir_security/<task_id>/`, **LOCAL ONLY**.
