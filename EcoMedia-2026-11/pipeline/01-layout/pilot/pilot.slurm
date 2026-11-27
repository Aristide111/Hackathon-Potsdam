#!/bin/bash
# Slurm array job: DocLayout-YOLO layout detection on the 120-page pilot (one shard per task).
#SBATCH --job-name=ecomedia-layout
#SBATCH --account=YOUR_ACCOUNT
#SBATCH --partition=gpu_v100
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --time=00:30:00
#SBATCH --array=0-3%4
#SBATCH --chdir=/path/to/workdir/ecomedia_layout/pilote_20261125
#SBATCH --output=/path/to/workdir/ecomedia_layout/pilote_20261125/logs/%A_%a.log
set -euo pipefail
export OMP_NUM_THREADS=4
venv/bin/python -u pilot.py "$SLURM_ARRAY_TASK_ID"
