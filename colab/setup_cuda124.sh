#!/usr/bin/env bash
# Install a self-contained CUDA 12.4 toolkit for torch 2.5/2.6+cu124 on a Colab VM.
# Why: Colab's /usr/local/cuda is 13.x; torch cu124 refuses to compile extensions with it.
# We extract only the needed NVIDIA .debs (~400 MB) instead of the 4 GB full toolkit.
set -euo pipefail
mkdir -p /content/cuda124 && cd /content/cuda124
BASE=https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64
DEBS=(
  cuda-nvcc-12-4_12.4.131-1_amd64.deb
  cuda-nvvm-12-4_12.4.131-1_amd64.deb
  cuda-cccl-12-4_12.4.127-1_amd64.deb
  cuda-cudart-dev-12-4_12.4.127-1_amd64.deb
  libcusparse-dev-12-4_12.3.1.170-1_amd64.deb
  libcublas-dev-12-4_12.4.5.8-1_amd64.deb
  libcusolver-dev-12-4_11.6.1.9-1_amd64.deb
  libcurand-dev-12-4_10.3.5.147-1_amd64.deb
  libcufft-dev-12-4_11.2.1.3-1_amd64.deb
)
for d in "${DEBS[@]}"; do
  [ -f "$d" ] || curl -fsSL --retry 3 --remove-on-error -o "$d" "$BASE/$d"
  dpkg-deb -x "$d" /content/cuda124
done
CUDA=/content/cuda124/usr/local/cuda-12.4
"$CUDA/bin/nvcc" --version | tail -1
