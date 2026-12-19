#!/usr/bin/env bash
# Satu perintah run NotaKu.
#   ./run.sh samples/nota-01-bersih.png   -> baca satu nota (+ CSV di sampingnya)
#   ./run.sh serve                        -> UI web lokal http://127.0.0.1:8765
set -euo pipefail
cd "$(dirname "$0")"
if [ "${1:-}" = "serve" ]; then
  exec python3 notaku.py serve --port "${2:-8765}"
fi
IMG="${1:-samples/nota-01-bersih.png}"
exec python3 notaku.py scan "$IMG" --csv "${IMG%.png}.csv"
