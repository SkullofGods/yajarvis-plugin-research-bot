"""Inside the offline container: localhost to a single provider Unix socket."""
import json
import base64
import shutil
import os
import pathlib
import socket
import socketserver
import subprocess
import sys
import threading


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        import select
        with socket.socket(socket.AF_UNIX) as remote:
            remote.connect('/provider.sock')
            while True:
                readable=select.select([remote,self.request],[],[],165)[0]
                if not readable:return
                for source in readable:
                    data=source.recv(32768)
                    if not data:return
                    (remote if source is self.request else self.request).sendall(data)


class Local(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
    def handle_error(self,*args):pass


def collect():
    files={};total=0
    for root,dirs,names in os.walk('/project'):
        dirs[:]=[d for d in dirs if not d.startswith('.') and d not in ('__pycache__','node_modules','venv','out','target','build','dist','CMakeFiles')]
        for name in names:
            p=pathlib.Path(root,name)
            if name.startswith('.') or p.is_symlink() or not p.is_file() or p.suffix in ('.pyc','.pyz','.zip','.class','.o','.a','.so','.jar','.exe','.dll'):continue
            if p.stat().st_size>1000000:continue
            try:body=p.read_text()
            except UnicodeError:continue
            if '\x00' in body:continue
            total+=p.stat().st_size
            if total>1500000 or len(files)>=100:raise ValueError('Too many files')
            files[str(p.relative_to('/project'))]=body
    return files


def artifact():
    out=pathlib.Path('/project/out')
    if out.is_symlink():return {}
    if pathlib.Path('build.sh').is_file() and not pathlib.Path('build.sh').is_symlink():
        if out.exists():shutil.rmtree(out)
        out.mkdir()
        r=subprocess.run(['sh','build.sh'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=80)
        if r.returncode:return {}
    if not out.is_dir() or out.is_symlink():return {}
    items={};total=0
    for root,dirs,names in os.walk(out):
        dirs[:]=[n for n in dirs if not n.startswith('.') and n not in ('node_modules','__pycache__')]
        for name in names:
            p=pathlib.Path(root,name)
            if name.startswith('.') or p.is_symlink() or not p.is_file():continue
            with p.open('rb') as inp:elf=inp.read(4)==b'\x7fELF'
            if elf and p.stat().st_size>1000000:
                subprocess.run(['strip','--strip-debug',str(p)],timeout=10,check=False,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            size=p.stat().st_size
            if not size:continue
            total+=size
            if total>10000000 or len(items)>=128:raise OverflowError
            items[str(p.relative_to(out))]=base64.b64encode(p.read_bytes()).decode('ascii')
    return items


if __name__=='__main__':
    interactive=sys.argv[1]=='terminal'
    task={} if interactive else json.loads(sys.stdin.read(100000))
    report=task.get('report') is True
    settings={'model':'routercheap/gpt-6.2-sol','snapshots':False,'providers':{'routercheap':{
        'name':'RouterCheap','package':'@opencode/ai/providers/openai-compatible',
        'settings':{'baseURL':'http://127.0.0.1:18768/v1','apiKey':'isolated'},
        'models':{'gpt-6.2-sol':{'name':'GPT 6.2 Sol'}}}}}
    if not interactive:
        tools=('read','edit') if report else ('read','edit','glob','grep','shell')
        settings['permissions']=[{'action':'*','resource':'*','effect':'deny'}]+[
            {'action':name,'resource':'*','effect':'allow'} for name in tools]
    home=pathlib.Path('/tmp/home');config=home/'.config/opencode/opencode.json'
    config.parent.mkdir(parents=True,exist_ok=True);config.write_text(json.dumps(settings))
    with Local(('127.0.0.1',18768),Relay) as proxy:
        threading.Thread(target=proxy.serve_forever,daemon=True).start()
        if interactive:
            raise SystemExit(subprocess.call(['opencode','--standalone']))
        result=subprocess.run(['opencode','run','--standalone','--model','routercheap/gpt-6.2-sol',task['prompt']],
            stdin=subprocess.DEVNULL,stdout=sys.stderr,timeout=365)
        if result.returncode:raise SystemExit(1)
        if report:
            path=pathlib.Path('/project/report.md')
            if path.is_symlink() or not path.is_file() or path.stat().st_size>80000:raise SystemExit(2)
            print(json.dumps({'report':path.read_text(encoding='utf-8')},ensure_ascii=False))
            raise SystemExit(0)
        files=collect()
        if not files:raise SystemExit(2)
        limit=False
        try:built=artifact() if task.get('build') else {}
        except OverflowError:built={};limit=True
        except (OSError,ValueError,subprocess.TimeoutExpired):built={}
        print(json.dumps({'files':files,'artifacts':built,'limit':limit},ensure_ascii=False))
