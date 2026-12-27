#!/bin/sh
set -eu
mode=${1:-terminal}
case "$mode" in
  terminal) flags=-it; name=yajarvis-sol-terminal; tmpmode=exec;;
  job) flags=-i; name=yajarvis-sol-job; tmpmode=exec;;
  *) exit 2;;
esac
uid=$(id -u yajarvis-sol)
gid=$(id -g yajarvis-sol)
cd /opt/yajarvis-opencode
exec docker run "$flags" --rm --init --name "$name" --network none --read-only --log-driver none \
  --memory=1550m --memory-swap=1550m --cpus=1.35 --pids-limit=128 --cap-drop ALL \
  --security-opt no-new-privileges --user "$uid:$gid" -w /project \
  --tmpfs "/project:rw,exec,nosuid,nodev,size=384m,uid=$uid,gid=$gid,mode=0700" \
  --tmpfs "/tmp:rw,$tmpmode,nosuid,nodev,size=448m,uid=$uid,gid=$gid,mode=0700" \
  -e HOME=/tmp/home -e TERM=xterm-256color -e LANG=C.UTF-8 -e PYTHONDONTWRITEBYTECODE=1 \
  -v /opt/yajarvis-opencode/opencode:/usr/local/bin/opencode:ro \
  -v /opt/yajarvis-opencode/client.py:/client.py:ro \
  -v /run/yajarvis-sol/provider.sock:/provider.sock:ro \
  yajarvis-sdk:1 python -I -B /client.py "$mode"
