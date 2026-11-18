#!/bin/zsh
# Safe online backup of SQLite database, settings, and project config (never deletes or touches models).
set -e
DATA_DIR="${DATA_DIR:-$HOME/Library/Application Support/LocalAI}"
DB_FILE="$DATA_DIR/databases/localai.db"
BACKUP_DIR="$DATA_DIR/backups"
TS="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

if [[ -f "$DB_FILE" ]]; then
  OUT_DB="$BACKUP_DIR/localai-db-$TS.sqlite"
  sqlite3 "$DB_FILE" ".backup '$OUT_DB'"
  shasum -a 256 "$OUT_DB"
  echo "Database backed up -> $OUT_DB"
else
  echo "No database file found at $DB_FILE (skipped DB backup)."
fi
