"""Inside the offline container: localhost to a single provider Unix socket."""
import json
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
        dirs[:]=[d for d in dirs if not d.startswith('.') and d not in ('__pycache__','node_modules','venv')]
        for name in names:
            p=pathlib.Path(root,name)
            if name.startswith('.') or p.is_symlink() or not p.is_file() or p.suffix in ('.pyc','.pyz','.zip'):continue
            total+=p.stat().st_size
            if total>500000 or len(files)>=24:raise ValueError('Too many files')
            files[str(p.relative_to('/project'))]=p.read_text()
    return files


if __name__=='__main__':
    interactive=sys.argv[1]=='terminal'
    settings={'model':'routercheap/gpt-6.2-sol','snapshots':False,'providers':{'routercheap':{
        'name':'RouterCheap','package':'@opencode/ai/providers/openai-compatible',
        'settings':{'baseURL':'http://127.0.0.1:18768/v1','apiKey':'isolated'},
        'models':{'gpt-6.2-sol':{'name':'GPT 6.2 Sol'}}}}}
    if not interactive:
        settings['permissions']=[{'action':'*','resource':'*','effect':'deny'}]+[
            {'action':name,'resource':'*','effect':'allow'} for name in ('read','edit','glob','grep','shell')]
    home=pathlib.Path('/tmp/home');config=home/'.config/opencode/opencode.json'
    config.parent.mkdir(parents=True,exist_ok=True);config.write_text(json.dumps(settings))
    with Local(('127.0.0.1',18768),Relay) as proxy:
        threading.Thread(target=proxy.serve_forever,daemon=True).start()
        if interactive:
            raise SystemExit(subprocess.call(['opencode','--standalone']))
        prompt=sys.stdin.read(80000)
        result=subprocess.run(['opencode','run','--standalone','--model','routercheap/gpt-6.2-sol',prompt],
            stdin=subprocess.DEVNULL,stdout=sys.stderr,timeout=450)
        if result.returncode:raise SystemExit(1)
        files=collect()
        if not files:raise SystemExit(2)
        print(json.dumps({'files':files},ensure_ascii=False))
