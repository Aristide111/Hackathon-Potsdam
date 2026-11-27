#!/bin/bash
# Slurm array job: SaT sentence segmentation and BGE-M3 sentence embeddings in one GPU pass (H100).
#SBATCH --job-name=ecomedia-sat-bge-phrases
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_h100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=00:30:00
#SBATCH --array=0-8%4
#SBATCH --output=/path/to/workdir/ecomedia_embeddings/logs/sat_phrases_%A_%a.out
#SBATCH --error=/path/to/workdir/ecomedia_embeddings/logs/sat_phrases_%A_%a.err

set -euo pipefail
export HF_HOME=/path/to/workdir/rag/hf
export HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=4

WORK=/path/to/workdir/ecomedia_embeddings
SHARDS=(
  lot1_shard_00.jsonl
  lot1_shard_01.jsonl
  lot1_shard_02.jsonl
  lot1_shard_03.jsonl
  lot1_shard_04.jsonl
  lot1_shard_05.jsonl
  lot2_shard_00.jsonl
  lot2_shard_01.jsonl
  lot2_shard_02.jsonl
)
FILE="${SHARDS[$SLURM_ARRAY_TASK_ID]}"
NAME=$(printf "phrases_shard_%02d" "${SLURM_ARRAY_TASK_ID}")

cd "${WORK}"
/path/to/workdir/rag/venv/bin/python -u sat_et_bge_phrases.py \
  "${WORK}/shards/${FILE}" \
  "${WORK}/sorties/${NAME}" \
  --revision 5617a9f61b028005a4858fdac845db406aefb181 \
  --lot 128 \
  --max 1024
