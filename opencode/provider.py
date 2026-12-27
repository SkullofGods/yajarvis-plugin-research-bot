"""Allow only Sol completions over the Unix socket. No host credentials enter the container."""
import http.client
import json
import os
import pathlib
import socketserver
from http.server import BaseHTTPRequestHandler

MODEL='gpt-6.2-sol'
SOCKET='/run/yajarvis-sol/provider.sock'


class Gateway(BaseHTTPRequestHandler):
    timeout=30
    def log_message(self,*args):pass

    def do_POST(self):
        if self.path!='/v1/chat/completions':return self.send_error(404)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<2000000:return self.send_error(413)
            body=json.loads(self.rfile.read(length))
            if body.get('model')!=MODEL or not isinstance(body.get('messages'),list):return self.send_error(403)
            allowed={'model','messages','stream','stream_options','tools','tool_choice','parallel_tool_calls',
                     'max_tokens','max_completion_tokens','temperature','top_p','reasoning_effort','stop','response_format'}
            body={k:v for k,v in body.items() if k in allowed}
            for key in ('max_tokens','max_completion_tokens'):
                if key in body:body[key]=min(int(body[key]),12000)
        except (ValueError,TypeError,AttributeError):return self.send_error(400)
        upstream=http.client.HTTPSConnection('router.cheap',timeout=150)
        try:
            upstream.request('POST',self.path,json.dumps(body,ensure_ascii=False).encode(),{
                'Content-Type':'application/json','Authorization':'Bearer '+self.server.key})
            res=upstream.getresponse()
            self.send_response(res.status)
            self.send_header('Content-Type',res.getheader('Content-Type','application/json'))
            self.send_header('Connection','close');self.end_headers()
            if res.status!=200:
                self.wfile.write(json.dumps({'error':{'message':'RouterCheap HTTP '+str(res.status)}}).encode());return
            while chunk:=res.read1(32768):self.wfile.write(chunk)
        except (OSError,http.client.HTTPException):self.close_connection=True
        finally:upstream.close()


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True
    def handle_error(self,*args):pass


if __name__=='__main__':
    key=pathlib.Path(os.environ['CREDENTIALS_DIRECTORY'],'sol').read_text().strip()
    pathlib.Path(SOCKET).unlink(missing_ok=True)
    with Server(SOCKET,Gateway) as server:
        os.chmod(SOCKET,0o600)
        server.key=key
        server.serve_forever()
