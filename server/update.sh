#!/bin/sh
# Run as root from the extracted 1.3.0 release. No configuration or key reads.
set -eu
umask 077
cd "$(dirname "$0")/.."
live=/opt/yajarvis-research
code=/opt/yajarvis-opencode
echo 'Stage: checking installation'
test "$(id -u)" = 0
test -f "$live/worker.py" || { echo 'Stage: worker missing';exit 1; }
test -f /etc/yajarvis-research.json || { echo 'Stage: configuration missing';exit 1; }
systemctl is-active --quiet yajarvis-research || { echo 'Stage: service not running';exit 1; }
echo 'Stage: testing new files'
python3 -B server/test_worker.py
python3 -I -B -c 'import pathlib; [compile(p.read_bytes(),str(p),"exec") for p in pathlib.Path("opencode").glob("*.py")]'
has_code=no
echo 'Stage: checking OpenCode'
if systemctl is-active --quiet yajarvis-code; then
  test -f "$code/runner.py" && test -f "$code/client.py" || exit 1
  if docker ps --format '{{.Names}}' | grep -qx 'yajarvis-sol-job'; then
    echo 'Stage: OpenCode busy. Finish the current job before updating.' >&2
    exit 1
  fi
  has_code=yes
fi
if cmp -s "$live/worker.py" server/worker.py && cmp -s "$live/report.py" server/report.py &&
   { test "$has_code" = no || { cmp -s "$code/runner.py" opencode/runner.py && cmp -s "$code/client.py" opencode/client.py; }; }; then
  echo "Research Bot 1.3.0 active. Already installed. OpenCode: $has_code"
  exit 0
fi
backup=$(mktemp -d /opt/research-rollback.XXXXXXXX)
echo "Backup: $backup"
for f in worker.py report.py test_worker.py; do
  if test -f "$live/$f"; then cp -p "$live/$f" "$backup/$f"; fi
done
if test "$has_code" = yes; then cp -p "$code/runner.py" "$code/client.py" "$backup/"; fi
restore(){
  trap - EXIT
  set +e
  for f in worker.py report.py test_worker.py; do
    if test -f "$backup/$f"; then cp -p "$backup/$f" "$live/$f"; else rm -f "$live/$f"; fi
  done
  if test "$has_code" = yes; then
    cp -p "$backup/runner.py" "$backup/client.py" "$code/"
    systemctl restart yajarvis-code
  fi
  systemctl restart yajarvis-research
  echo 'Update failed; restored the previous files.' >&2
  exit 1
}
trap restore EXIT
echo 'Stage: installing'
systemctl stop yajarvis-research
if test "$has_code" = yes; then
  install -m 0644 opencode/runner.py opencode/client.py "$code/"
  systemctl restart yajarvis-code
fi
install -m 0644 server/worker.py server/report.py server/test_worker.py "$live/"
systemctl start yajarvis-research
echo 'Stage: verifying services and files'
sleep 2
systemctl is-active --quiet yajarvis-research
cmp -s "$live/worker.py" server/worker.py
cmp -s "$live/report.py" server/report.py
if test "$has_code" = yes; then systemctl is-active --quiet yajarvis-code; fi
trap - EXIT
echo "Research Bot 1.3.0 active. OpenCode updated: $has_code"
