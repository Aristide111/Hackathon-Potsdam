#!/bin/bash
# Slurm array job: BGE-M3 embeddings of OCR blocks, batch 1 (V100).
#SBATCH --job-name=ecomedia-bge-lot1
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_v100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:45:00
#SBATCH --array=0-5%6
#SBATCH --output=/path/to/workdir/ecomedia_embeddings/logs/lot1_%A_%a.out
#SBATCH --error=/path/to/workdir/ecomedia_embeddings/logs/lot1_%A_%a.err

set -euo pipefail
export HF_HOME=/path/to/workdir/rag/hf
export HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=4

WORK=/path/to/workdir/ecomedia_embeddings
SHARD=$(printf "%02d" "${SLURM_ARRAY_TASK_ID}")
ENTREE="${WORK}/shards/lot1_shard_${SHARD}.jsonl"
SORTIE="${WORK}/sorties/lot1_shard_${SHARD}"

cd "${WORK}"
/path/to/workdir/rag/venv/bin/python -u calculer_bge_m3.py \
  "${ENTREE}" "${SORTIE}" \
  --revision 5617a9f61b028005a4858fdac845db406aefb181 \
  --lot 64 \
  --max 1024
