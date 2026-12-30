import c3 as c,logging,resource,time,threading,socket,os; logging.disable(50)
from tools.custom_tools import WebScraperTool
def serve():
    s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("127.0.0.1",8696)); s.listen()
    while True:
        k,_=s.accept(); req=k.recv(1000)
        try:
            if b"/big" in req:
                body=b"<p>"+b"x"*(50*1024*1024); k.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n\r\n"%len(body)+body)
            else:
                k.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 6\r\n\r\n")
                for _ in range(6): time.sleep(5); k.sendall(b"a")
        except OSError: pass
        k.close()
threading.Thread(target=serve,daemon=True).start()
m=lambda:resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
a=m(); n=len(WebScraperTool()._run("http://127.0.0.1:8696/big")); print("50MB page: returned",n,"peak RSS +",m()-a,"MB")
t=time.time(); WebScraperTool()._run("http://127.0.0.1:8696/slow"); print("slow held %.0fs"%(time.time()-t))
print("file://",WebScraperTool()._run("file:///etc/hostname")[:60])
