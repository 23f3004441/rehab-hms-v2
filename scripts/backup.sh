#!/usr/bin/env sh
set -eu
# Run from the project root. No passwords are passed on the host command line.
mkdir -p backups
backup_path="backups/restore-$(date +%Y%m%d-%H%M%S).dump"
umask 077
docker compose exec -T db sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-acl' > "$backup_path"
if [ ! -s "$backup_path" ]; then
  echo 'Backup empty; verify database access.' >&2
  exit 1
fi
printf 'Backup created: %s\n' "$backup_path"
