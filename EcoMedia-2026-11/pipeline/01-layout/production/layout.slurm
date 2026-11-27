#!/bin/bash
# Slurm job: DocLayout-YOLO layout detection on one production batch (manifest passed as $1).
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_v100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --time=02:00:00
#SBATCH --chdir=/path/to/workdir/ecomedia_layout/production_20261125
#SBATCH --output=/path/to/workdir/ecomedia_layout/production_20261125/logs/%x_%j.log
set -euo pipefail
export OMP_NUM_THREADS=4
../pilote_20261125/venv/bin/python -u detect.py "$1"
