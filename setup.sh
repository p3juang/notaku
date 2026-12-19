#!/usr/bin/env bash
# NotaKu setup: unduh model resmi VisionPsy2-850M GGUF + llama.cpp.
# Lewati unduhan bila file sudah ada (lokal ./models,./bin atau ../models,../bin).
set -euo pipefail
cd "$(dirname "$0")"

MODEL=VisionPsy2-850M-q4_k_m-imat.gguf
MMPROJ=mmproj-VisionPsy2-850M-q8.gguf
HF=https://huggingface.co/qvac/VisionPsy2-850M-GGUF/resolve/main
LLAMA_TAR=llama-b13507-bin-ubuntu-x64.tar.gz
LLAMA_URL=https://github.com/ggml-org/llama.cpp/releases/download/b13507/$LLAMA_TAR

have() { [ -f "$1" ] || [ -f "../$1" ]; }

mkdir -p models bin
if have "models/$MODEL"; then echo "model sudah ada, lewati unduh"; else
  echo "mengunduh $MODEL (463,7 MB)…"; curl -L -o "models/$MODEL" "$HF/$MODEL"; fi
if have "models/$MMPROJ"; then echo "mmproj sudah ada, lewati unduh"; else
  echo "mengunduh $MMPROJ (113,6 MB)…"; curl -L -o "models/$MMPROJ" "$HF/$MMPROJ"; fi
if have "bin/llama-mtmd-cli"; then echo "llama.cpp sudah ada, lewati unduh"; else
  echo "mengunduh llama.cpp b13507…"
  curl -L -o "$LLAMA_TAR" "$LLAMA_URL"
  tar -xzf "$LLAMA_TAR" -C bin --strip-components=1
  rm -f "$LLAMA_TAR"
fi
echo "setup selesai. Coba: ./run.sh samples/nota-01-bersih.png"
