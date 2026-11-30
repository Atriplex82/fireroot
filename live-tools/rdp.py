import socket, json, sys, time, argparse

class RDP:
    def __init__(self, host, port=52222, timeout=6):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.settimeout(timeout)
        # Keep unread bytes between calls because TCP reads can span messages.
        self.buf = b""
        self.hello = None
    def _recv_packet(self):
        while b":" not in self.buf:
            d = self.s.recv(65536)
            if not d: raise EOFError
            self.buf += d
        nstr, rest = self.buf.split(b":", 1)
        n = int(nstr)
        # A socket read can end partway through the message body.
        while len(rest) < n:
            d = self.s.recv(65536)
            if not d: raise EOFError
            rest += d
        # Decode one message and keep any bytes belonging to later messages.
        pkt, self.buf = rest[:n], rest[n:]
        return json.loads(pkt)
    def recv(self):
        return self._recv_packet()
    def send(self, obj):
        data = json.dumps(obj).encode()
        # Measure the encoded bytes since character and byte counts can differ.
        self.s.sendall(str(len(data)).encode()+b":"+data)
    def call(self, obj, want=None, timeout=6):
        self.send(obj)
        # Set an idle timeout for each receive operation. It stays set on the socket.
        self.s.settimeout(timeout)
        out=[]
        while True:
            try:
                p = self.recv()
            except socket.timeout:
                # A timeout still returns any messages already collected.
                break
            out.append(p)
            # With no requested keys, collect messages until a receive times out.
            if want and any(w in p for w in want):
                break
        return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--host',default='192.168.178.165')
    ap.add_argument('--port',type=int,default=52222)
    ap.add_argument('--send')   # raw json packet to send
    ap.add_argument('--eval')   # evaluate JS in first tab
    ap.add_argument('--to', default='root')
    args=ap.parse_args()
    r=RDP(args.host,args.port)
    hello=r.recv()
    # Show a preview of the response to keep terminal output short.
    print("HELLO:",json.dumps(hello)[:400])
    if args.send:
        p=json.loads(args.send)
        if 'to' not in p: p['to']=args.to
        for x in r.call(p, want=None, timeout=5):
            print("PKT:",json.dumps(x)[:3000])
        return
    tabs=r.call({"to":"root","type":"listTabs"}, want=["tabs","error"], timeout=8)
    for t in tabs: print("PKT:",json.dumps(t)[:4000])
    if args.eval and tabs:
        # find tabs array
        tablist=None
        for t in tabs:
            if 'tabs' in t: tablist=t['tabs']
        if tablist:
            tab=tablist[0]
            print("ATTACH:",tab.get('actor'),tab.get('consoleActor'))
            r.call({"to":tab['actor'],"type":"attach"},want=["type"],timeout=5)
            ca=tab.get('consoleActor')
            for x in r.call({"to":ca,"type":"evaluateJS","text":args.eval},want=["result","error"],timeout=8):
                print("EVAL:",json.dumps(x)[:4000])
    r.s.close()

if __name__=='__main__':
    main()
