param([Parameter(Mandatory=$true)][string]$Server,[int]$Port=22)
$ErrorActionPreference='Stop'
if ($Server -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]+$' -or $Port -lt 1 -or $Port -gt 65535) {throw 'Invalid server'}
$remote=@'
set -eu
umask 077
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cd "$stage"
mkdir server opencode
'@
foreach($name in 'server/worker.py','server/report.py','server/test_worker.py','server/update.sh','opencode/runner.py','opencode/client.py') {
  $src=[IO.File]::ReadAllText((Join-Path $PSScriptRoot $name)).Replace("`r",'')
  $encoded=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($src))
  $remote+="`necho '$encoded' | base64 -d > $name"
}
$remote+="`nsh server/update.sh`n"
$remote | & ssh -T -o StrictHostKeyChecking=yes -o ConnectTimeout=12 -p $Port "root@$Server" "sed 's/\x0d$//' | sh -s 2>&1"
if ($LASTEXITCODE) {throw 'Server update failed'}
