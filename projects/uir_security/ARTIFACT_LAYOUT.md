# `uir_security` Artifact Layout

Consistent with the repository-wide Two-Tier layout (modeled on `dlg_gnn` and documented in [PROJECT_LAYOUT.md](../../docs/architecture/uir_base/PROJECT_LAYOUT.md)), `uir_security` separates shared core code, active project portals, historical archives, and local-only private artifacts.

## Ownership and Dependency Boundaries

| Layer | Canonical Path | Ownership & Rules |
|---|---|---|
| **Shared Core** | `../../src/llm_trust/`, `../../src/uir_common/`, `../../crates/` | Domain-neutral runtime, schemas, and Rust workspace. Must never import `projects.uir_security` or benchmark gold labels. No duplicate copies or symlinks inside `projects/uir_security/`. |
| **Project Docs & Specs** | `docs/` | Security models, TCB assumptions, resource semantics, and invariant matrices (`docs/README.md`). |
| **Reusable Inputs** | `resources/` | Cross-milestone shared resources (`resources/README.md`). |
| **Evaluation Code** | `evaluation/` | Milestone-versioned evaluation packages (`llm_security*`, `scie_v4*`). Existing frozen code is never modified for layout cleanup. |
| **Project Scripts** | `scripts/` | Lightweight verification, delivery audit, and task-scaffolding facades (`verify_project.py`, `new_milestone_task.py`). |
| **Tier 1 Active Results** | `results/<task_id>/` | Active milestone numeric data, manifests, figures, logs, and task reports (`data/`, `reports/`, `figures/`, `resources/`, `logs/`, `manifests/`). All paper/manuscript/submission folders have been moved out of `results/` into `papers/`. |
| **Tier 2 Historical Archive** | `../../archive/uir_security/results/` | Historical development rounds and preclosure/interrupted runs. |
| **Manuscript Workspace** | `papers/` | Local-only TeX/PDF/draft, submission, and page-review workspace (`papers/v4_4_hete_electronics_2026_11_08/`, `v4_3_hete_electronics_2026_10_23/`, `v4_2_hete_electronics_2026_10_21/`, `v4_scie_acceptance_2026_10_21/`, `v3_2_final_package/`, `v3_2_llm_security/`, `v3_2_llm_security_closure/`). Byte moves from `results/` are recorded in `papers/PAPER_RELOCATION_MANIFEST.json` with zero symlinks. |
| **Internal Work Reports** | `../../docs/work_reports/uir_security/<task_id>/` | Owner exception: private work orders, independent reviews, and internal execution reports stay at root `docs/work_reports/uir_security/`, **LOCAL ONLY**. |

## Tier 1 vs. Tier 2 Result Disposition

| Directory / Milestone | Tier & Location | Visibility | Notes |
|---|---|---|---|
| `hete_electronics_v4_4_2026_11_08` | Tier 1 (`results/`) | Local-only | Current Track B local delivery (181-file manifest); paper/visual/handoff-paper artifacts moved to `papers/v4_4_hete_electronics_2026_11_08/`. |
| `hete_electronics_v4_3_2026_10_23` | Tier 1 (`results/`) | Local-only | Bounded comparison delivery (241-file manifest); paper/submission/visual/source-tex artifacts moved to `papers/v4_3_hete_electronics_2026_10_23/`. |
| `hete_electronics_v4_2_2026_10_21` | Tier 1 (`results/`) | Local-only | Electronics reference delivery; manuscript/submission/visual/PDF/ZIP artifacts moved to `papers/v4_2_hete_electronics_2026_10_21/`. |
| `scie_acceptance_2026_10_21_v4` | Tier 1 (`results/`) | Local-only | SCIE V4 reinforcement outputs; manuscript/bundle artifacts moved to `papers/v4_scie_acceptance_2026_10_21/`. |
| `HETE_UIR_ZTA_V3_2_FINAL_PACKAGE` | Tier 1 (`results/`) | Public candidate | Canonical V3.2 final package; `manuscript/` moved to `papers/v3_2_final_package/`. |
| `llm_security_v3_2`, `llm_security_v3_2_closure` | Tier 1 (`results/`) | Public candidate | Canonical V3.2 evaluation and closure evidence; `manuscript/` moved to `papers/v3_2_llm_security*/`. |
| `llm_security`, `llm_security_v2`, `llm_security_v3`, `llm_security_v3_1`, `llm_security_v3_1_preclosure`, `llm_security_v3_prevalidation`, `llm_security_v3_2_*_20260908` | Tier 2 (`../../archive/uir_security/results/`) | Historical archive | Preserved historical benchmark rounds and interrupted runs; resolved via `uir_common.paths.recorded_path()`. |

## Publication Visibility Policy

- `projects/uir_security/.gitignore` excludes `papers/`, `*.tex`, `*.bib`, `*.pdf`, `*.cls`, `*.sty`, `*.bst`, `*.aux`, `*.bbl`, `*.blg`, `*.zip`, `**/private/`, `**/raw_private/`, `**/submission_private/`, `**/manuscript_private/`, and manuscript-builder scripts.
- All paper/manuscript/submission folders moved out of `results/` into `papers/` use explicit folder placement with zero symbolic links; `scripts/verify_project.py --mode deliveries` translates frozen manifest paths through `papers/PAPER_RELOCATION_MANIFEST.json` without modifying frozen manifests.
- **Note on tracked files**: `evaluation/scie_v4_3/paper.py`, `evaluation/scie_v4_3/build.py`, and `evaluation/scie_v4_4/manuscript.py` are currently tracked in Git and SHA-256 pinned in local V4.3/V4.4 delivery manifests; untracking them is deferred to repository-wide publication cleanup so local frozen hashes remain intact.
- `publication_status` remains `HOLD` until explicit signed author and institutional release decisions.
