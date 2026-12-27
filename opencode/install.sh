#!/bin/sh
set -eu
cd /opt/yajarvis-opencode
test -x ./opencode
if ! id yajarvis-sol >/dev/null 2>&1; then useradd --system --no-create-home --shell /usr/sbin/nologin yajarvis-sol; fi
python3 -I -B - <<'PY'
import os,json,pathlib
c=json.load(open('/etc/yajarvis-research.json'))
assert c['models'].get('sol')=='gpt-6.2-sol'
key=c.get('keys',{}).get('sol') or c['model_key']
assert key and '\n' not in key
os.umask(0o077)
path=pathlib.Path('/etc/yajarvis-sol.key')
path.write_text(key);path.chmod(0o600)
PY
chmod 644 client.py provider.py
chmod 755 launch.sh
install -m 755 terminal.sh /usr/local/bin/jarvis-code
install -m 700 settings.py /usr/local/bin/jarvis-search
install -m 700 sdk.py /usr/local/bin/jarvis-sdk
install -m 644 yajarvis-sol.service /etc/systemd/system/
install -m 644 yajarvis-code.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable yajarvis-sol
systemctl restart yajarvis-sol
systemctl enable --now yajarvis-code
systemctl is-active yajarvis-sol
