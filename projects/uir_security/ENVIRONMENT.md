# `uir_security` Environment

## Portable Verification Requirements

- **No-GPU integrity & contract smoke (`verify`, `deliveries`, `status`)**: Python 3.12 or newer using the Python standard library.
- **Test suite (`tests`)**: `pytest>=8` plus optional evaluation dependencies declared in root [`pyproject.toml`](../../pyproject.toml) (`[project.optional-dependencies]`), with the shared core editable-installed (`python -m pip install --no-deps --no-build-isolation -e .`).

## Current Workstation Baseline (Provenance Record)

The active local development and evaluation baseline follows `D:\_Work\goat_bank\dev_env.md` (`Ubuntu 26.04.1 LTS` on WSL2, `-d Ubuntu`):

| Component | Version / Specification | Location / Pin |
|---|---|---|
| Host OS / RAM | Windows + WSL2 Ubuntu 26.04.1 LTS; 32 GB host RAM (20 GB WSL2 allocation) | Always invoke WSL with `wsl.exe -d Ubuntu` |
| Shared Python venv | Python `3.14.4`, PyTorch `2.14.1+cu130`, CUDA runtime `13.0`, PyG `2.8.0.post1`, PyGOD `1.1.0` | `/mnt/d/_Work/goat_bank/.venv_cuda` |
| Rust toolchain | `rustc 1.99.0 (b940084d7 2026-09-28)`, `cargo 1.99.0 (5f94df478 2026-08-27)` | `/home/sam/.cargo/bin` |
| Laptop GPU | NVIDIA RTX 4070 Laptop GPU (8,188 MiB) | `GPU-d85076de-b5c8-b1c8-f901-421545b321fd` |
| External GPU (eGPU) | NVIDIA RTX 3090 (24,576 MiB) | `GPU-ab53069a-3217-ee09-80f8-748b5fdbd156` |
| Local Ollama models | `Qwen3-4B`, `Qwen3.8-27B`, `Ministral 3 14B Instruct` | Local model storage only (Git-excluded) |

> **Provenance note**: The workstation paths, GPU UUIDs, and local model names above record the current host setup; they are not portable guarantees on external machines. Always select GPUs by UUID rather than numeric index when running multi-GPU local experiments.
