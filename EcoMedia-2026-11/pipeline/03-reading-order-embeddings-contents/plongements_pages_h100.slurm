#!/bin/bash
# Slurm array job: BGE-M3 embeddings of reading-ordered pages (H100).
#SBATCH --job-name=ecomedia-bge-pages-h100
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_h100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=00:20:00
#SBATCH --array=0-2%3
#SBATCH --output=/path/to/workdir/ecomedia_embeddings/logs/pages_h100_%A_%a.out
#SBATCH --error=/path/to/workdir/ecomedia_embeddings/logs/pages_h100_%A_%a.err

set -euo pipefail
export HF_HOME=/path/to/workdir/rag/hf
export HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=4

WORK=/path/to/workdir/ecomedia_embeddings
SHARD=$(printf "%02d" "${SLURM_ARRAY_TASK_ID}")
ENTREE="${WORK}/shards_pages/pages_shard_${SHARD}.jsonl"
SORTIE="${WORK}/sorties/pages_shard_${SHARD}"

cd "${WORK}"
/path/to/workdir/rag/venv/bin/python -u calculer_bge_m3.py \
  "${ENTREE}" "${SORTIE}" \
  --revision 5617a9f61b028005a4858fdac845db406aefb181 \
  --lot 128 \
  --max 1024
