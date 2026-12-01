# `uir_security` Evaluation Modules

Milestone-versioned evaluation packages under `projects/uir_security/evaluation/`. Frozen packages are preserved unmodified to maintain exact SHA-256 delivery integrity.

| Package | Role | Entry / Documentation |
|---|---|---|
| `scie_v4_4/` | Current Track B live inference & native AgentDojo study | [scie_v4_4/README.md](scie_v4_4/README.md) |
| `scie_v4_3/` | V4.3 bounded comparison (composition, audit mutations, public-fact renderer) | [scie_v4_3/README.md](scie_v4_3/README.md) |
| `scie_v4_2/` | V4.2 electronics reference engine and external evaluation | [scie_v4_2/README.md](scie_v4_2/README.md) |
| `scie_v4/` | V4 SCIE reinforcement mechanism suite | [scie_v4/README.md](scie_v4/README.md) |
| `llm_security_v3_2/` | Canonical V3.2 public campaign & closure verification | — |
| `llm_security_v3_1/`, `llm_security_v3/`, `llm_security/` | Historical V1–V3.1 evaluation implementations | — |

Run project verification via [`../reproduce.sh`](../reproduce.sh) or [`../scripts/verify_project.py`](../scripts/verify_project.py) rather than re-executing historical writers against frozen result directories.
