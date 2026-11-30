import socket, json
SOCK='/tmp/rdp_bridge.sock'
def req(obj, timeout=40):
    s=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(timeout); s.connect(SOCK)
    s.sendall(json.dumps(obj).encode()+b'\n')
    data=b''
    while not data.endswith(b'\n'):
        d=s.recv(65536)
        if not d: break
        data+=d
    s.close()
    return json.loads(data.decode())
