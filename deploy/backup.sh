#!/usr/bin/env bash
# Nightly backup of the database and uploaded files, kept 14 days.   bash deploy/backup.sh [target-dir]
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
dest="${1:-$HOME/instaveda-backups}"; mkdir -p "$dest"; ts=$(date +%F-%H%M)
docker compose exec -T db sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --routines --default-character-set=utf8mb4 "$MYSQL_DATABASE"' | gzip > "$dest/db-$ts.sql.gz"
docker run --rm -v instaveda_uploads:/u:ro -v "$dest":/b alpine tar czf "/b/uploads-$ts.tar.gz" -C /u . 2>/dev/null || true
find "$dest" -type f \( -name 'db-*.sql.gz' -o -name 'uploads-*.tar.gz' \) -mtime +14 -delete
echo "Backup written to $dest ($ts)"
