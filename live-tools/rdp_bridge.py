import socket, json, time, os, sys, traceback, threading, http.client
sys.path.insert(0,'/tmp')
from rdp import RDP
HOST='192.168.178.165'; SOCK='/tmp/rdp_bridge.sock'; READY='/tmp/rdp_bridge.ready'; LOG='/tmp/rdp_bridge.log'
def log(*a):
    line=time.strftime('%H:%M:%S ')+' '.join(str(x) for x in a)+'\n'
    with open(LOG,'a') as f: f.write(line)
    # Flush stdout so a log watcher sees each message immediately.
    print(line, end='', flush=True)
def nrc(key):
    body=('<?xml version="1.0" encoding="utf-8"?>'
      '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
      '<s:Body><u:X_SendKey xmlns:u="urn:panasonic-com:service:p00NetworkControl:1">'
      '<X_KeyEvent>%s</X_KeyEvent></u:X_SendKey></s:Body></s:Envelope>' % key)
    try:
        c=http.client.HTTPConnection(HOST,55000,timeout=3)
        c.request('POST','/nrc/control_0',body.encode(),{'Content-Type':'text/xml; charset="utf-8"','SOAPAction':'"urn:panasonic-com:service:p00NetworkControl:1#X_SendKey"'})
        return c.getresponse().status
    except Exception as e:
        return 'ERR'
def approve_loop(stop):
    # send OK a few times while the dialog is expected to appear
    time.sleep(0.8)
    for i in range(12):
        if stop.is_set(): return
        st=nrc('NRC_ENTER-ONOFF'); log('auto-OK',i,st)
        time.sleep(0.8)
class Bridge:
    def __init__(self):
        self.r=None; last=None
        for attempt in range(1,3):
            log('connect attempt',attempt)
            stop=threading.Event()
            if os.environ.get('AUTO_OK')=='1':
                th=threading.Thread(target=approve_loop,args=(stop,),daemon=True); th.start()
            try:
                self.r=RDP(HOST, timeout=120)
                self.hello=self.r.recv()
                stop.set()
                log('hello', json.dumps(self.hello)[:120])
                break
            except Exception as e:
                stop.set(); last=e
                log('attempt failed',repr(e))
                try: self.r.s.close()
                except: pass
                time.sleep(1.2)
        else:
            raise last or EOFError('no handshake')
        self.prefix=self.hello.get('testConnectionPrefix','')
        self.web=None; self.dev=None; self.apps={}
        self.discover()
        log('ready')
    def call(self,to,typ,t=12,want=None,**kw):
        p={"to":to,"type":typ}; p.update(kw)
        self.r.send(p); out=[]; self.r.s.settimeout(t)
        while True:
            try: x=self.r.recv()
            except socket.timeout: break
            out.append(x)
            if want and any(w in x for w in want): break
        return out
    def discover(self):
        lt=self.call("root","listTabs",t=10,want=["tabs"])
        for x in lt:
            if 'webappsActor' in x:
                self.web=x['webappsActor']; self.dev=x.get('deviceActor')
        log('actors', self.web, self.dev)
    def ensure_app(self, mu):
        run=self.call(self.web,"listRunningApps",t=8,want=["apps"])
        running=any(mu in (x.get('apps') or []) for x in run)
        if not running:
            self.call(self.web,"launch",manifestURL=mu,t=8,want=["from"]); time.sleep(1.2)
        res=self.call(self.web,"getAppActor",manifestURL=mu,t=12,want=["actor","error"])
        tab=None
        for x in res:
            if isinstance(x.get('actor'),dict): tab=x['actor']
        if not tab: return None,res
        if mu not in self.apps:
            self.call(tab['actor'],"attach",t=8,want=["type"])
            self.apps[mu]=tab
        return self.apps[mu],res
    def do_eval(self, mu, expr):
        tab,res=self.ensure_app(mu)
        if not tab: return {"error":"noAppActor","raw":res}
        out=self.call(tab['consoleActor'],"evaluateJS",t=25,text=expr,want=["result","exception","error"])
        for x in out:
            if 'result' in x: return {"result":x['result']}
            if 'exception' in x: return {"exception":x.get('exception')}
            if 'error' in x: return {"error":x.get('error')}
        return {"raw":out}
    def do_screenshot(self):
        res=self.call(self.dev,"screenshotToDataURL",t=20,want=["value"])
        val=None
        for x in res:
            if 'value' in x: val=x['value']
        if isinstance(val,dict) and val.get('type')=='longString':
            actor=val['actor']; n=val['length']; chunks=[]; s=0
            while s<n:
                e=min(s+65536,n)
                out=self.call(actor,"substring",t=20,start=s,end=e,want=["substring"])
                sub=''
                for o in out:
                    if 'substring' in o: sub=o['substring']
                if not sub: break
                chunks.append(sub); s=e
            return {"data":''.join(chunks)}
        return {"data":val}
    def handle(self,req):
        op=req.get('op')
        if op=='ping': return {"ok":True,"pid":os.getpid()}
        if op=='eval': return self.do_eval(req['manifestURL'],req['expr'])
        if op=='screenshot': return self.do_screenshot()
        if op=='webapps':
            return {"packets": self.call(self.web,req['type'],t=req.get('timeout',15),want=req.get('want'),**req.get('params',{}))}
        if op=='raw':
            return {"packets": self.call(req['to'],req['type'],t=req.get('timeout',15),want=req.get('want'),**req.get('params',{}))}
        if op=='actors': return {"web":self.web,"device":self.dev,"apps":list(self.apps)}
        return {"error":"unknown op"}
def main():
    try:
        b=Bridge()
    except Exception as e:
        log('fatal init', repr(e)); return
    # Remove any socket path left by an earlier bridge process before binding.
    if os.path.exists(SOCK): os.unlink(SOCK)
    srv=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); srv.bind(SOCK); srv.listen(8)
    # Publish the PID once the server socket is listening.
    open(READY,'w').write(str(os.getpid()))
    log('listening on', SOCK)
    # Serve one connection at a time and send one response per connection.
    while True:
        c,_=srv.accept()
        try:
            # A request can arrive in several reads. Stop at a newline or EOF.
            data=b''
            while not data.endswith(b'\n'):
                d=c.recv(65536)
                if not d: break
                data+=d
            if not data.strip(): c.close(); continue
            req=json.loads(data.decode())
            log('req', req.get('op'), str({k:v for k,v in req.items() if k!='expr'})[:200])
            resp=b.handle(req)
            c.sendall(json.dumps(resp).encode()+b'\n')
        except Exception as e:
            # Keep the traceback preview in the server log and return a short error.
            log('handler error', repr(e), traceback.format_exc()[:400])
            try: c.sendall(json.dumps({"error":repr(e)}).encode()+b'\n')
            except: pass
        # Release the client socket even if parsing or sending fails.
        finally:
            try: c.close()
            except: pass
if __name__=='__main__':
    main()
