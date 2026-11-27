#!/bin/bash
# Slurm job: BGE-M3 embeddings of one JSONL export (pilot).
#SBATCH --job-name=ecomedia-embeddings
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_v100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:20:00
set -euo pipefail
export HF_HOME=/path/to/workdir/rag/hf
export OMP_NUM_THREADS=4
test "$#" -eq 3
/path/to/workdir/rag/venv/bin/python -u calculer_bge_m3.py "$1" "$2" --revision "$3" --lot 16
