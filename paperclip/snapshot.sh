#!/bin/sh
# Creates a restricted recovery bundle on the server. Run on that server as root.
set -eu
cd /opt/narimato-paperclip
backup_started="$(date +%s)"
# A failed database dump must say why: its output is only discarded when it succeeds.
if ! native="$(docker exec -u node narimato-paperclip node --import ./cli/node_modules/tsx/dist/loader.mjs cli/src/index.ts db:backup --retention-days 7 --json 2>&1)"; then
  printf 'database dump failed: %s\n' "$(printf '%s' "$native" | tail -n 5)" >&2
  exit 1
fi
umask 077
mkdir -p /root/paperclip-backups
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
bundle="/root/paperclip-backups/paperclip-recovery-$stamp.tar.gz"
factory_snapshot="/root/paperclip-backups/factory-$stamp.sqlite3"
if [ -f /var/lib/narimato-factory/factory.sqlite3 ]; then
  python3 /opt/narimato-factory/worker.py backup "$factory_snapshot"
  set -- opt/narimato-factory etc/systemd/system/narimato-factory.service "${factory_snapshot#/}"
else
  set --
fi
if [ -f /etc/paperclip-classscout.env ]; then
  set -- "$@" etc/paperclip-classscout.env
fi
if [ -f /etc/paperclip-brave.env ]; then
  set -- "$@" etc/paperclip-brave.env
fi
if [ -f /etc/paperclip-perplexity.env ]; then
  set -- "$@" etc/paperclip-perplexity.env
fi
if [ -f /etc/paperclip-segmind.env ]; then
  set -- "$@" etc/paperclip-segmind.env
fi
if [ -f /etc/paperclip-racket.env ]; then
  set -- "$@" etc/paperclip-racket.env
fi
if [ -f /etc/paperclip-slg.env ]; then
  set -- "$@" etc/paperclip-slg.env
fi
if [ -d /opt/source-exchange/dashboard ]; then
  set -- "$@" opt/source-exchange/dashboard
fi
if [ -f /etc/caddy/source-exchange-dashboard.caddy ]; then
  set -- "$@" etc/caddy/source-exchange-dashboard.caddy
fi
if [ -d /etc/systemd/system/narimato-factory.service.d ]; then
  set -- "$@" etc/systemd/system/narimato-factory.service.d
fi
for unit in native-reporting.socket native-reporting@.service; do
  if [ -f "/etc/systemd/system/$unit" ]; then
    set -- "$@" "etc/systemd/system/$unit"
  fi
done
for helper in snapshot.sh archive_snapshot.py backup_retention.py backup.py scheduled-backup.py restore-drill.py configure-slg.py; do
  if [ -f "/opt/narimato-paperclip/$helper" ]; then
    set -- "$@" "opt/narimato-paperclip/$helper"
  fi
done
# One completed SQL recovery point plus persistent files and credentials; hourly history stays separate.
python3 /opt/narimato-paperclip/archive_snapshot.py --output "$bundle" --since "$backup_started" opt/narimato-paperclip/.env opt/narimato-paperclip/compose.yaml opt/narimato-paperclip/local-ai.json opt/narimato-paperclip/access opt/narimato-paperclip/data etc/paperclip-access.env etc/paperclip-local-ai.env etc/caddy/Caddyfile etc/systemd/system/paperclip-access.service "$@"
chmod 600 "$bundle"
# The bundle holds the factory snapshot. The loose copy goes only once it is listed inside; otherwise stop and keep it.
if [ -f "$factory_snapshot" ]; then
  tar -tzf "$bundle" "${factory_snapshot#/}" >/dev/null
  rm -f -- "$factory_snapshot"
fi
printf '%s\n' "$bundle"
