#!/bin/bash
# Slurm array job: BGE-M3 embeddings of CoEvolution Quarterly editorial units.
#SBATCH --job-name=ecomedia-bge-cq-unites
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_h100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=00:20:00
#SBATCH --output=/path/to/workdir/ecomedia_embeddings/logs/cq_unites_%j.out
#SBATCH --error=/path/to/workdir/ecomedia_embeddings/logs/cq_unites_%j.err

set -euo pipefail
export HF_HOME=/path/to/workdir/rag/hf
export HF_HUB_OFFLINE=1
export OMP_NUM_THREADS=4

WORK=/path/to/workdir/ecomedia_embeddings
cd "${WORK}"
/path/to/workdir/rag/venv/bin/python -u calculer_bge_m3.py \
  "${WORK}/coevolution_unites_bge.jsonl" \
  "${WORK}/sorties/coevolution_unites" \
  --revision 5617a9f61b028005a4858fdac845db406aefb181 \
  --lot 128 \
  --max 1024
