from common import *
import resource, time
from tools.custom_tools import WebScraperTool
s=WebScraperTool()
rss=lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
for mb in (50,200):
    a=rss(); t=time.time(); out=s._run(f"http://127.0.0.1:8632/big?mb={mb}")
    print(f"S1 body={mb}MB: peak RSS {a}->{rss()} MB, {time.time()-t:.1f}s, returned chars={len(out)}")
t=time.time(); s._run("http://127.0.0.1:8632/drip?n=30")
print(f"S2 slow-drip (1 byte/2s): call held {time.time()-t:.0f}s although timeout=10")
