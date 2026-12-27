#!/usr/bin/python3 -IB
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

path=Path('/etc/yajarvis-research.json')
if os.geteuid()!=0:sys.exit('Run as root')
cfg=json.loads(path.read_text())
if sys.argv[1:]==['token']:
    print(cfg['token'])
    sys.exit()
if sys.argv[1:]==['address']:
    print(cfg['bind'])
    sys.exit()
provider=input('Search provider (tavily / router / cancel): ').strip()
if provider not in ('tavily','router'):sys.exit('Cancelled')
token=getpass.getpass('Dedicated API key: ').strip()
if not token:sys.exit('Cancelled')
sys.path.insert(0,'/opt/yajarvis-research')
from worker import sources_for,Failure
cfg.pop('tavily',None);cfg.pop('web_key',None)
cfg['tavily' if provider=='tavily' else 'web_key']=token
try:
    if not list(sources_for(cfg,'Python documentation')):sys.exit('No results. Settings unchanged.')
except Failure as exc:sys.exit(str(exc)+'; unchanged')
if input('Test passed. Restart bot and discard pending jobs? [y/N] ')!='y':sys.exit('Cancelled')
os.umask(0o077)
tmp=path.with_suffix('.search-new')
with tmp.open('x') as f:json.dump(cfg,f)
tmp.replace(path)
subprocess.run(['systemctl','restart','yajarvis-research'],check=True)
print('Search updated')
