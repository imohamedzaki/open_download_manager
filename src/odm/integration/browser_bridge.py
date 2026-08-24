from __future__ import annotations
import argparse,json,time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from queue import Queue,Empty
from threading import Event,Thread
from urllib.parse import urlparse

@dataclass(slots=True)
class BridgeState:
    running:bool=False;host:str='127.0.0.1';port:int=17654;pending:int=0;last_error:str='';captures_received:int=0;captures_processed:int=0;resource_batches_received:int=0;resources_received:int=0;decisions_processed:int=0;probes_processed:int=0

class BrowserBridgeServer:
    def __init__(self,capture_handler=None,host='127.0.0.1',port=17654,resources_handler=None,decision_handler=None,rules_handler=None,probe_handler=None,format_capture_handler=None):
        self.capture_handler=capture_handler or (lambda payload:None);self.resources_handler=resources_handler or (lambda payload:None);self.decision_handler=decision_handler or (lambda payload:{'intercept':True,'reason':'default'});self.rules_handler=rules_handler or (lambda:{});self.probe_handler=probe_handler or (lambda payload:{'ok':False,'error':'Format probing is not available.'});self.format_capture_handler=format_capture_handler or (lambda payload:{'accepted':False,'error':'Format downloads are not available.'})
        self.host=host;self.port=int(port);self.state=BridgeState(host=host,port=int(port));self._server=None;self._server_thread=None;self._worker_thread=None;self._stop=Event();self._queue=Queue(maxsize=300)
    @property
    def endpoint(self):return f'http://{self.host}:{self.state.port}'
    def start(self):
        if self.state.running:return True
        owner=self
        class Handler(BaseHTTPRequestHandler):
            server_version='ODMBridge/0.9'
            def log_message(self,format,*args):return
            def _origin(self):return self.headers.get('Origin','')
            def _allowed(self):
                o=self._origin();return o.startswith('chrome-extension://') or o.startswith('moz-extension://') or o=='chrome-extension://odm-test'
            def _cors(self):
                if self._allowed():
                    o=self._origin();self.send_header('Access-Control-Allow-Origin',o);self.send_header('Vary','Origin');self.send_header('Access-Control-Allow-Headers','Content-Type, X-ODM-Client');self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS')
            def _json(self,status,payload):
                data=json.dumps(payload).encode();self.send_response(status);self._cors();self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            def _authorized(self):
                if not self._allowed():self._json(403,{'ok':False,'error':'Extension origin required'});return False
                if self.headers.get('X-ODM-Client','')!='browser-extension':self._json(403,{'ok':False,'error':'Invalid ODM client'});return False
                return True
            def _payload(self):
                try:length=int(self.headers.get('Content-Length','0'))
                except ValueError:length=0
                if length<=0 or length>2*1024*1024:raise ValueError('Invalid payload size')
                payload=json.loads(self.rfile.read(length).decode())
                if not isinstance(payload,dict):raise ValueError('Object expected')
                return payload
            def do_OPTIONS(self):
                if not self._allowed():self._json(403,{'ok':False,'error':'Origin not allowed'});return
                self.send_response(204);self._cors();self.end_headers()
            def do_GET(self):
                path=urlparse(self.path).path
                if path=='/health':
                    self._json(200,{'ok':True,'name':'Open Download Manager Browser Bridge','version':'0.9.0','running':owner.state.running,'pending':owner._queue.qsize(),'captures_received':owner.state.captures_received,'captures_processed':owner.state.captures_processed,'resource_batches_received':owner.state.resource_batches_received,'resources_received':owner.state.resources_received,'decisions_processed':owner.state.decisions_processed,'probes_processed':owner.state.probes_processed,'last_error':owner.state.last_error});return
                if path=='/rules':
                    if not self._allowed():self._json(403,{'ok':False,'error':'Extension origin required'});return
                    try:self._json(200,{'ok':True,**(owner.rules_handler() or {})})
                    except Exception as e:self._json(500,{'ok':False,'error':str(e)})
                    return
                self._json(404,{'ok':False,'error':'Not found'})
            def do_POST(self):
                path=urlparse(self.path).path
                if path not in {'/capture','/decision','/resources','/probe'}:self._json(404,{'ok':False,'error':'Not found'});return
                if not self._authorized():return
                try:payload=self._payload()
                except Exception as e:self._json(400,{'ok':False,'error':str(e)});return
                if path=='/decision':
                    try:
                        result=owner.decision_handler(payload) or {};owner.state.decisions_processed+=1;self._json(200,{'ok':True,'intercept':bool(result.get('intercept',False)),**result})
                    except Exception as e:owner.state.last_error=str(e);self._json(500,{'ok':False,'intercept':False,'error':str(e)})
                    return
                if path=='/probe':
                    url=str(payload.get('url','')).strip()
                    if not url.startswith(('http://','https://')):self._json(400,{'ok':False,'error':'HTTP/HTTPS URL required'});return
                    try:
                        result=owner.probe_handler(payload) or {};owner.state.probes_processed+=1;self._json(200,{'ok':True,**result})
                    except Exception as e:owner.state.last_error=str(e);self._json(500,{'ok':False,'error':str(e)})
                    return
                if path=='/resources':
                    resources=payload.get('resources')
                    if not isinstance(resources,list):self._json(400,{'ok':False,'error':'resources array required'});return
                    payload['resources']=resources[:500]
                    try:
                        result=owner.resources_handler(payload);owner.state.resource_batches_received+=1;owner.state.resources_received+=len(payload['resources']);self._json(202,{'ok':True,'accepted':True,'resources':len(payload['resources']),'stored':result if isinstance(result,int) else None})
                    except Exception as e:owner.state.last_error=str(e);self._json(500,{'ok':False,'error':str(e)})
                    return
                url=str(payload.get('url','')).strip()
                if not url.startswith(('http://','https://')):self._json(400,{'ok':False,'error':'HTTP/HTTPS URL required'});return
                if str(payload.get('format_id') or '').strip():
                    # Format-specific captures (from the in-page overlay picker) are
                    # resolved and started synchronously so the extension can surface
                    # a real success/failure instead of a blind "accepted".
                    try:
                        result=owner.format_capture_handler(payload) or {}
                        status=200 if result.get('accepted') else 502
                        self._json(status,{'ok':bool(result.get('accepted')),**result})
                    except Exception as e:owner.state.last_error=str(e);self._json(500,{'ok':False,'accepted':False,'error':str(e)})
                    return
                cid=f'cap-{int(time.time()*1000)}-{owner.state.captures_received+1}';payload['capture_id']=cid
                try:owner._queue.put_nowait(payload)
                except Exception:self._json(503,{'ok':False,'error':'Capture queue full'});return
                owner.state.captures_received+=1;owner.state.pending=owner._queue.qsize();self._json(202,{'ok':True,'accepted':True,'capture_id':cid})
        try:
            self._server=ThreadingHTTPServer((self.host,self.port),Handler);self._server.daemon_threads=True;self.state.port=int(self._server.server_address[1]);self.state.last_error=''
        except OSError as e:self.state.last_error=str(e);self.state.running=False;return False
        self._stop.clear();self.state.running=True;self._server_thread=Thread(target=self._server.serve_forever,name='odm-browser-bridge',daemon=True);self._worker_thread=Thread(target=self._worker_loop,name='odm-browser-captures',daemon=True);self._server_thread.start();self._worker_thread.start();return True
    def stop(self):
        self._stop.set();server=self._server;self._server=None
        if server:
            try:server.shutdown();server.server_close()
            except Exception:pass
        for th in (self._server_thread,self._worker_thread):
            if th and th.is_alive():th.join(timeout=2)
        self.state.running=False
    def restart(self,port=None):
        self.stop()
        if port is not None:self.port=int(port);self.state.port=int(port)
        return self.start()
    def _worker_loop(self):
        while not self._stop.is_set():
            try:payload=self._queue.get(timeout=.25)
            except Empty:continue
            self.state.pending=self._queue.qsize()
            try:self.capture_handler(payload);self.state.captures_processed+=1;self.state.last_error=''
            except Exception as e:self.state.last_error=str(e)
            finally:self._queue.task_done();self.state.pending=self._queue.qsize()

def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=17654);a=p.parse_args();bridge=BrowserBridgeServer(lambda payload:print(json.dumps(payload,indent=2)),port=a.port)
    if not bridge.start():raise SystemExit(bridge.state.last_error)
    print(f'ODM browser bridge listening on {bridge.endpoint}')
    try:
        while True:time.sleep(1)
    except KeyboardInterrupt:bridge.stop()
if __name__=='__main__':main()
