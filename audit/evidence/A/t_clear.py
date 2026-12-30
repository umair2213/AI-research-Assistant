from common import *
import requests, urllib.request
def stop(*a, **k):
    print("outbound (blocked, not sent):", str(a[0]).split("?")[0]); raise OSError("blocked by test")
requests.get = stop; urllib.request.urlopen = stop
from tools.builtin_tools import get_builtin_tools
from mcp_server.mcp_client import get_local_mcp_tools
for t, arg in ((get_builtin_tools()[-1], "solar power"), (get_local_mcp_tools()[0], "solar power")):
    try: t.invoke(arg)
    except Exception as e: print(t.name, type(e).__name__)
