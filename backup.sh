#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p backups
if [ ! -f "data/mhatre.db" ]; then
  echo "No database found at data/mhatre.db yet."
  exit 1
fi
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="backups/mhatre_auto_${STAMP}.db"
.venv/bin/python -c "
import sqlite3
src = sqlite3.connect('data/mhatre.db')
dst = sqlite3.connect('${OUT}')
src.backup(dst)
dst.close()
src.close()
"
echo "Backup saved: ${OUT}"
# Keep latest 30 backups to save laptop space
ls -1t backups/mhatre_auto_*.db 2>/dev/null | tail -n +31 | xargs -r rm -f
