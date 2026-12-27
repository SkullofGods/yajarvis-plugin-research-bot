#!/usr/bin/python3 -IB
"""Install only supported Debian SDK bundles in the isolated build image."""
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path('/var/lib/yajarvis-code')
PACKAGES={
    'clang':'clang lld', 'mingw':'g++-mingw-w64-x86-64-posix', 'pascal':'fp-compiler',
    'fortran':'gfortran','haskell':'ghc','mono':'mono-mcs mono-runtime','kotlin':'kotlin',
    'scala':'scala','elixir':'elixir','perl':'perl','gtk':'libgtk-3-dev',
    'sdl':'libsdl2-dev','qt':'qt6-base-dev','math':'python3-numpy python3-scipy',
    'pillow':'python3-pil','requests':'python3-requests','flask':'python3-flask',
    'boost':'libboost-dev','opencv':'libopencv-dev','nasm':'nasm',
}
ALIASES={'mono':'c#|csharp|mono','mingw':'mingw|win64|windows x64','qt':'qt6|qt 6',
         'math':'numpy|scipy','pascal':'pascal|паскаль','fortran':'fortran|фортран','sdl':'sdl2','gtk':'gtk3'}


def detect(topic):
    return [key for key in PACKAGES if re.search(r'(?<!\w)(?:'+ALIASES.get(key,key)+r')(?!\w)',topic,re.I)][:3]


def ensure(keys):
    if not keys:return
    if not set(keys)<=PACKAGES.keys():raise ValueError('Unknown bundle')
    with (ROOT/'sdk.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        state=ROOT/'sdk.json'
        installed=set(json.loads(state.read_text())) if state.exists() else set()
        missing=sorted(set(keys)-installed)
        if not missing:return
        if shutil.disk_usage(ROOT).free < 8*1024**3:raise OSError('Disk reserve')
        packages=' '.join(PACKAGES[x] for x in missing)
        recipe=('FROM yajarvis-sdk:1\nRUN apt-get update && DEBIAN_FRONTEND=noninteractive '
                'apt-get install -y --no-install-recommends '+packages+' && rm -rf /var/lib/apt/lists/*\n')
        subprocess.run(['docker','build','--rm','--force-rm','-t','yajarvis-sdk:1','-'],input=recipe.encode(),
                       timeout=180,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        state.write_text(json.dumps(sorted(installed|set(missing))))


if __name__=='__main__':
    if len(sys.argv)==1:print('Available:',', '.join(sorted(PACKAGES)))
    else:
        ensure(sys.argv[1:]);print('SDK ready:',*sys.argv[1:])
