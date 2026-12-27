#!/bin/sh
set -eu
[ "$(id -u)" = 0 ] || exit 1
cd /opt/yajarvis-research
if ! id yajarvis-research >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin yajarvis-research
fi
install -m 644 yajarvis-research.service /etc/systemd/system/
systemctl daemon-reload
if [ "${1:-}" = '--prepare' ]; then exit 0; fi
python3 -I -B setup.py
systemctl enable yajarvis-research
systemctl restart yajarvis-research
systemctl is-active yajarvis-research
