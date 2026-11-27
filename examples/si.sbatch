#!/usr/bin/env bash
#SBATCH --job-name=si-scf
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --mem=512M
#SBATCH --time=00:05:00
#SBATCH --output=si-%j.out
set -euo pipefail
input=$(realpath -e "${1:-/opt/dft/examples/si.in}")
scratch=$(mktemp -d "/scratch/si-${SLURM_JOB_ID}.XXXXXX")
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
echo "job=$SLURM_JOB_ID node=$(hostname) scratch=$scratch input=$input"
pw.x -in "$input"
