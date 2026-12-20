#!/bin/sh
# Put a database backup back. Run in the deploy folder:
#   sh restore.sh backups/db_2027-01-05_0300.sql.gz
# It REPLACES everything in the database with the backup. The server is stopped meanwhile.
set -eu
file="${1:?Give the backup file, e.g. backups/db_2027-01-05_0300.sql.gz}"
[ -f "$file" ] || { echo "No such file: $file"; exit 1; }
printf 'This replaces ALL data in the database with %s. Type yes to go on: ' "$file"
read answer
[ "$answer" = "yes" ] || { echo "Cancelled. Nothing changed."; exit 1; }
docker compose stop api
case "$file" in
  *.gz) gunzip -c "$file" ;;
  *) cat "$file" ;;
esac | docker compose exec -T db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root "$MYSQL_DATABASE"'
docker compose start api
echo "Restored from $file."
