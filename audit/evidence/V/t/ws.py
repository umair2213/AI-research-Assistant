import socket,base64,os,sys
def hs(origin,host):
    s=socket.create_connection(("127.0.0.1",8691),timeout=5)
    s.sendall((f"GET /_stcore/stream HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: streamlit\r\nOrigin: {origin}\r\n\r\n").encode())
    print(sys.argv[1],"Origin",origin,"Host",host,"->",s.recv(100).split(b"\r\n")[0].decode()); s.close()
hs("http://evil.example","127.0.0.1:8691"); hs("http://rebind.example:8691","rebind.example:8691")
