#!/bin/sh
# Runs inside the "backup" container: once a day, a copy of the database and the uploaded files
# into deploy/backups/. Database copies older than BACKUP_KEEP_DAYS days are deleted.
set -eu
KEEP="${BACKUP_KEEP_DAYS:-14}"
echo "backup: started (keeping $KEEP days)"
while true; do
  stamp=$(date +%Y-%m-%d_%H%M)
  file="/backups/db_${stamp}.sql"
  if mysqldump -h db -u root --single-transaction --no-tablespaces --routines "$MIT_DB_NAME" > "$file.part"; then
    mv "$file.part" "$file"
    if command -v gzip >/dev/null 2>&1; then gzip -f "$file"; fi
    echo "backup: database saved ($(ls "$file"* | head -1))"
  else
    rm -f "$file.part"
    echo "backup: DATABASE BACKUP FAILED" >&2
  fi
  mkdir -p /backups/uploads
  cp -Ru /uploads/. /backups/uploads/ && echo "backup: uploaded files copied"
  find /backups -maxdepth 1 -name 'db_*' -mtime +"$KEEP" -delete
  sleep 86400
done
