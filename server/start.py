"""Open the WireGuard listener, then permanently drop privileges before accepting jobs."""
import ctypes
import ipaddress
import json
import os
import pwd
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import worker


def listen(config):
    container=config.get('container')
    libc=ctypes.CDLL(None,use_errno=True)
    with open('/proc/self/ns/net','rb') as original:
        def switch(fd):
            if libc.setns(fd,0x40000000):raise OSError(ctypes.get_errno(),'setns failed')
        if container:
            pid=int(subprocess.check_output(['docker','inspect','--format','{{.State.Pid}}',container]))
            if pid<=1:raise RuntimeError('VPN container unavailable')
            with open(f'/proc/{pid}/ns/net','rb') as target:switch(target.fileno())
        try:
            sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_BINDTODEVICE,config['device'].encode()+b'\0')
            sock.bind((str(ipaddress.IPv4Address(config['bind'])),18766))
            sock.listen(8)
        finally:
            if container:switch(original.fileno())
    return sock


if __name__=='__main__':
    config=json.loads(Path('/etc/yajarvis-research.json').read_text())
    listener=listen(config)
    user=pwd.getpwnam('yajarvis-research')
    os.setgroups([]); os.setgid(user.pw_gid); os.setuid(user.pw_uid)
    if os.geteuid()==0:raise RuntimeError('Worker cannot run as root')
    worker.serve(config,listener)
