#!/bin/sh
set -eu
case ${1:-open} in
  open) exec tmux new-session -A -s yajarvis-sol '/opt/yajarvis-opencode/launch.sh terminal' ;;
  status) docker ps --filter name=yajarvis-sol --format '{{.Names}}: {{.Status}}' ;;
  export) exec docker exec yajarvis-sol-terminal python -I -B -c 'import sys,zipfile,io,base64;sys.path.insert(0,"/");from client import collect;files=collect();assert files,"No files";b=io.BytesIO();z=zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED);[z.writestr(k,v) for k,v in files.items()];z.close();print(base64.b64encode(b.getvalue()).decode())' ;;
  close) docker rm -f yajarvis-sol-terminal ;;
  *) echo 'Usage: jarvis-code [open|status|export|close]' >&2; exit 2;;
esac
