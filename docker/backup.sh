#!/usr/bin/env bash
# LogCore OS — Backup Script
# Creates a timestamped archive of all user data: the Brain files (+ auth) and
# a dump of the PostgreSQL database (db/logcore.dump inside the archive).
#
# Restore (stack stopped except the database):
#   tar -xzf logcore-backup-<date>.tar.gz            # gives brain/ and db/
#   docker exec -i logcore-postgres pg_restore -U logcore -d logcore \
#       --clean --if-exists < db/logcore.dump
#
# ⚠️  SECRET-GRADE OUTPUT: the archive contains brain/_system/auth.json (bcrypt
#     password hashes), Finance/simplefin.json (bank access URLs), and the VAPID
#     push keys. Treat every backup file as sensitive — store it with
#     restrictive permissions and, ideally, encrypted (see below).
#
# Usage:
#   bash docker/backup.sh                    # saves to ./backups/
#   bash docker/backup.sh /path/to/backups   # saves to a custom path
#
# Encryption (opt-in — requires gpg on the host):
#   BACKUP_GPG_RECIPIENT=you@example.com bash docker/backup.sh   # asymmetric (public key)
#   BACKUP_PASSPHRASE='correct horse …'     bash docker/backup.sh # symmetric (passphrase)
#   When either is set the plaintext tarball is removed and only the .gpg file is kept.
#
# Automated (add to host cron):
#   0 3 * * * /path/to/logcoreos/docker/backup.sh >> /var/log/logcore-backup.log 2>&1

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="${1:-$REPO_ROOT/backups}"
TIMESTAMP="$(date +%Y-%m-%d_%H-%M-%S)"
ARCHIVE="$BACKUP_DIR/logcore-backup-$TIMESTAMP.tar.gz"

mkdir -p "$BACKUP_DIR"
# Backups hold secret-grade data — keep the directory owner-only.
chmod 700 "$BACKUP_DIR" 2>/dev/null || true

# Auth data lives in brain/_system/ — covered by the brain/ backup below
if [ ! -d "$REPO_ROOT/brain" ]; then
  echo "ERROR: brain/ directory not found at $REPO_ROOT/brain — nothing to back up."
  exit 1
fi

# Database dump (records live in PostgreSQL). Taken with pg_dump inside the
# database container, custom format, so `pg_restore` can bring back everything
# or one table. It rides inside the same archive as `db/logcore.dump`.
#   BACKUP_SKIP_DB=1   files only (e.g. the stack is stopped on purpose)
PG_CONTAINER="${PG_CONTAINER:-logcore-postgres}"
STAGING="$(mktemp -d "$BACKUP_DIR/.staging-XXXXXX")"
STAGING="$(cd "$STAGING" && pwd)"   # absolute: tar's second -C is relative to its first
trap 'rm -f "$STAGING/db/logcore.dump" 2>/dev/null; rmdir "$STAGING/db" "$STAGING" 2>/dev/null || true' EXIT
DB_TAR_ARGS=()
if [ "${BACKUP_SKIP_DB:-}" = "1" ]; then
  echo "NOTE: BACKUP_SKIP_DB=1 — this backup has the Brain files only, NOT the database."
elif ! command -v docker > /dev/null 2>&1 \
  || ! docker inspect "$PG_CONTAINER" > /dev/null 2>&1; then
  # An instance from before the database existed (it is updating INTO this
  # version): there is nothing to dump yet, the files are the whole truth.
  echo "NOTE: no '$PG_CONTAINER' container — backing up the Brain files only."
else
  mkdir -p "$STAGING/db"
  if ! docker exec "$PG_CONTAINER" pg_dump -U logcore -d logcore -Fc \
      > "$STAGING/db/logcore.dump" || [ ! -s "$STAGING/db/logcore.dump" ]; then
    echo "ERROR: database dump failed (is the '$PG_CONTAINER' container running?)."
    echo "       Start the stack and retry, or set BACKUP_SKIP_DB=1 for a files-only backup."
    exit 1
  fi
  chmod 600 "$STAGING/db/logcore.dump"
  DB_TAR_ARGS=(-C "$STAGING" db/logcore.dump)
fi

# Create archive (brain/_system/auth.json is included automatically)
tar -czf "$ARCHIVE" -C "$REPO_ROOT" brain/ "${DB_TAR_ARGS[@]}"
chmod 600 "$ARCHIVE"

# Verify the archive is valid before rotating old backups
if ! tar -tzf "$ARCHIVE" > /dev/null 2>&1; then
  echo "ERROR: Backup verification failed — archive may be corrupt: $ARCHIVE"
  rm -f "$ARCHIVE"
  exit 1
fi

# Optional encryption. When configured, the plaintext tarball is replaced by a .gpg file.
FINAL="$ARCHIVE"
if [ -n "${BACKUP_GPG_RECIPIENT:-}" ] || [ -n "${BACKUP_PASSPHRASE:-}" ]; then
  if ! command -v gpg > /dev/null 2>&1; then
    echo "ERROR: encryption requested but 'gpg' is not installed. Aborting (plaintext removed)."
    rm -f "$ARCHIVE"
    exit 1
  fi
  ENC="$ARCHIVE.gpg"
  if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then
    gpg --batch --yes --trust-model always -o "$ENC" -e -r "$BACKUP_GPG_RECIPIENT" "$ARCHIVE"
  else
    printf '%s' "$BACKUP_PASSPHRASE" \
      | gpg --batch --yes --passphrase-fd 0 -o "$ENC" -c "$ARCHIVE"
  fi
  chmod 600 "$ENC"
  rm -f "$ARCHIVE"
  FINAL="$ENC"
  echo "Backup saved, verified, and encrypted: $FINAL"
else
  echo "Backup saved and verified: $FINAL"
  echo "NOTE: this archive is UNENCRYPTED and contains password hashes + bank access URLs."
  echo "      Store it encrypted / access-restricted, or set BACKUP_GPG_RECIPIENT / BACKUP_PASSPHRASE."
fi

# Keep only the 30 most recent backups (plaintext or encrypted). nullglob: with
# no .gpg files at all, an unmatched pattern used to make `ls` exit 2, which
# under pipefail failed this whole script AFTER a good backup (the updater then
# logged "Backup warning" on every run; found 2026-11-30).
shopt -s nullglob
EXISTING=("$BACKUP_DIR"/logcore-backup-*.tar.gz "$BACKUP_DIR"/logcore-backup-*.tar.gz.gpg)
shopt -u nullglob
if [ "${#EXISTING[@]}" -gt 30 ]; then
  ls -t "${EXISTING[@]}" | tail -n +31 | xargs -r rm --
fi

echo "Done. Total backups: $(( ${#EXISTING[@]} > 30 ? 30 : ${#EXISTING[@]} ))"
