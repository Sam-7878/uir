#!/usr/bin/env bash
# Task 125 experiment queue (resumable: every runner skips finished keys). Start with:
#   setsid nohup bash projects/uir_base/electronics_research/stage125/run_queue.sh > <TASK>/logs/queue_125.log 2>&1 &
set -uo pipefail
cd "$(dirname "$0")/../../../.."
source /mnt/d/_Work/goat_bank/.venv_cuda/bin/activate
T=projects/uir_base/results/125_electronics_multiagent_expansion_2026_11_29
M=projects.uir_base.electronics_research.stage125
step() { echo "[$(date -u +%FT%TZ)] START $1"; shift; "$@"; echo "[$(date -u +%FT%TZ)] END rc=$?"; }
while pgrep -f "stage125.run_main --split pilot" >/dev/null; do sleep 60; done
nvidia-smi -L | grep -q "RTX 3090" || { echo "RTX 3090 missing: stop"; exit 1; }
[ -f $T/frontend/NL_SET_125.jsonl ] || step nl_paraphrase python -m $M.run_nl paraphrase
step adversarial python -m $M.run_main --split adversarial --ecosystems cargo --models qwen3-4b ministral-14b qwen3.8-27b \
     --conditions B0 B1 B2 B3 B4 UIR-T UIR-T-ISO --tag run
step main python -m $M.run_main --split main --conditions B0 B1 B2 B3 B4 UIR-T UIR-G UIR-T-ISO --tag run
step multiagent python -m $M.run_multiagent --tag run
step exposure python -m $M.run_main --split exposure --conditions UIR-POST-T --tag run
step slot_render python -m $M.run_main --split main --conditions UIR-S --tag slot
echo "[$(date -u +%FT%TZ)] QUEUE DONE"
