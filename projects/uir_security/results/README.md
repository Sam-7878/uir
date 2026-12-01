# `uir_security` Milestone Results

Task-specific numeric data, reports, figures, logs, and provenance manifests live under `projects/uir_security/results/<task_id>/`. All manuscript, TeX, submission, and page-review folders have been explicitly moved out of `results/` into [`../papers/`](../papers/README.md) with zero symbolic links (provenance recorded in `../papers/PAPER_RELOCATION_MANIFEST.json`).

## Tier 1 Active Task Workspaces

| Task Directory | Scope | Visibility | Entry Point |
|---|---|---|---|
| `hete_electronics_v4_4_2026_11_08/` | V4.4 Track B live inference & native AgentDojo probes | Local-only | [README.md](hete_electronics_v4_4_2026_11_08/README.md) |
| `hete_electronics_v4_3_2026_10_23/` | V4.3 paired composition, audit mutations, and output contract | Local-only | [README.md](hete_electronics_v4_3_2026_10_23/README.md) |
| `hete_electronics_v4_2_2026_10_21/` | V4.2 electronics reference study | Local-only | [README.md](hete_electronics_v4_2_2026_10_21/README.md) |
| `scie_acceptance_2026_10_21_v4/` | V4 SCIE reinforcement outputs | Local-only | [README.md](scie_acceptance_2026_10_21_v4/README.md) |
| `HETE_UIR_ZTA_V3_2_FINAL_PACKAGE/` | Canonical V3.2 final package (`manuscript/` relocated to `papers/v3_2_final_package/`) | Public candidate | [FINAL_PACKAGE_MANIFEST.json](HETE_UIR_ZTA_V3_2_FINAL_PACKAGE/FINAL_PACKAGE_MANIFEST.json) |
| `llm_security_v3_2/`, `llm_security_v3_2_closure/` | Canonical V3.2 evaluation & closure runs | Public candidate | — |

Historical V1–V3.1 runs and interrupted preclosure directories are preserved in Tier 2 at [`../../../archive/uir_security/results/`](../../../archive/uir_security/results/).

Create a fresh local-only milestone workspace with:

```bash
/mnt/d/_Work/goat_bank/.venv_cuda/bin/python projects/uir_security/scripts/new_milestone_task.py <task_id>
```
