param([Parameter(Mandatory=$true)][string]$Server,[int]$Port=22,[switch]$PrepareOnly)
$ErrorActionPreference='Stop'
if ($Server -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]+$' -or $Port -lt 1 -or $Port -gt 65535) {throw 'Invalid server'}
$dir='/opt/yajarvis-research'
$remote="set -eu`ninstall -d -m 755 $dir`ncd $dir`n"
foreach ($file in 'worker.py','report.py','start.py','setup.py','install.sh','yajarvis-research.service','test_worker.py') {
  $src=[IO.File]::ReadAllText((Join-Path $PSScriptRoot "server\$file")).Replace("`r",'')
  $data=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($src))
  $remote+="echo '$data' | base64 -d > $file.new`nchmod 644 $file.new`nmv $file.new $file`n"
}
$remote+="python3 -B test_worker.py`nsh install.sh --prepare`n"
$remote | & ssh -o StrictHostKeyChecking=ask -p $Port "root@$Server" "sed 's/\x0d$//' | sh -s"
if ($LASTEXITCODE) {throw 'Could not prepare worker'}
if (!$PrepareOnly) {
  & ssh -tt -o StrictHostKeyChecking=yes -p $Port "root@$Server" "cd $dir && sh install.sh"
  if ($LASTEXITCODE) {throw 'Setup incomplete'}
}
