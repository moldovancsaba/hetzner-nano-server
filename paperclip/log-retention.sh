#!/bin/sh
# Keep 24 hours of server logs and no more. Run as root on the host; safe to run again.
# Used on both hosts, research (Paperclip) and inference.
#
# The system journal keeps a rolling 24 hours (25 at most, because files close hourly).
# Text logs and container logs are emptied every night, with no old copies.
# A first run on a host can remove the journal's last day too: until then one journal file holds old and new lines.
# `docker logs --tail` was seen to hang on a just-emptied container log; give it a `timeout`.
set -eu

saved=/root/log-config-before-24h.tgz
[ -f "$saved" ] || tar -czf "$saved" /etc/logrotate.conf /etc/logrotate.d /etc/sysstat 2>/dev/null

install -d /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/50-keep-24h.conf <<'CONF'
[Journal]
MaxRetentionSec=24h
MaxFileSec=1h
SystemMaxUse=1G
CONF

# Every rotated log: once a day, no old copy, whatever its size.
sed -E -i \
  -e 's/^([[:space:]]*)(weekly|monthly|yearly)[[:space:]]*$/\1daily/' \
  -e 's/^([[:space:]]*)rotate[[:space:]]+[0-9]+/\1rotate 0/' \
  -e '/^[[:space:]]*(minsize|maxsize|size|maxage|delaycompress)([[:space:]]|$)/d' \
  /etc/logrotate.conf /etc/logrotate.d/*

[ ! -f /etc/sysstat/sysstat ] || sed -i -E 's/^HISTORY=.*/HISTORY=1/' /etc/sysstat/sysstat

systemctl restart systemd-journald

# Remove what is already older than a day.
journalctl --rotate
journalctl --vacuum-time=24h
# The vacuum skips journals left under another machine id by the server image.
find /var/log/journal -type f -name '*.journal*' -mtime +1 -delete
find /var/log -xdev -type f \( -name '*.gz' -o -name '*.[0-9]' \) ! -path '/var/log/journal/*' -mtime +0 -delete
[ ! -d /var/log/sysstat ] || find /var/log/sysstat -type f -mtime +0 -delete
# A file nothing has written to for a day holds only old lines: empty it.
find /var/log -xdev -type f ! -path '/var/log/journal/*' ! -name lastlog ! -name faillog -mtime +0 -size +0 -exec truncate -s 0 {} +
rm -f /etc/logrotate.d/docker-containers
logrotate -f /etc/logrotate.conf

# Added after the forced rotation so today's container log is kept until tonight.
cat > /etc/logrotate.d/docker-containers <<'CONF'
/var/lib/docker/containers/*/*-json.log {
    daily
    rotate 0
    copytruncate
    missingok
    notifempty
}
CONF

# The saved kernel start-up messages are rewritten at boot and by updates, with their own old copies.
cat > /etc/logrotate.d/boot-messages <<'CONF'
/var/log/dmesg {
    daily
    rotate 0
    missingok
    postrotate
        rm -f /var/log/dmesg.[0-9] /var/log/dmesg.[0-9].gz
    endscript
}
CONF
