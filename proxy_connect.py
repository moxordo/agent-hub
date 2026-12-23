#!/usr/bin/env python3
import base64, os, select, socket, sys
from urllib.parse import unquote, urlparse
host, port = sys.argv[1], int(sys.argv[2])
p = urlparse(os.environ['HTTPS_PROXY'])
s = socket.create_connection((p.hostname, 3130), timeout=20)
headers = [f'CONNECT {host}:{port} HTTP/1.1', f'Host: {host}:{port}', 'Proxy-Connection: keep-alive']
if p.username:
    raw = f"{unquote(p.username)}:{unquote(p.password or '')}".encode()
    headers.append('Proxy-Authorization: Basic ' + base64.b64encode(raw).decode())
s.sendall(('\r\n'.join(headers) + '\r\n\r\n').encode())
data = b''
while b'\r\n\r\n' not in data:
    chunk = s.recv(4096)
    if not chunk:
        raise SystemExit('proxy closed during CONNECT')
    data += chunk
head, rest = data.split(b'\r\n\r\n', 1)
if b' 200 ' not in head.split(b'\r\n')[0]:
    raise SystemExit('proxy CONNECT failed: ' + head.split(b'\r\n')[0].decode(errors='replace'))
if rest:
    os.write(1, rest)
s.setblocking(False)
while True:
    r, _, _ = select.select([0, s], [], [])
    if 0 in r:
        chunk = os.read(0, 65536)
        if not chunk:
            break
        s.sendall(chunk)
    if s in r:
        chunk = s.recv(65536)
        if not chunk:
            break
        os.write(1, chunk)
