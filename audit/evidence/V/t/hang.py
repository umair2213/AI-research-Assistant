import os,sys,time,logging,json,urllib.request; logging.disable(50)
sys.path.insert(0,os.environ["V"]+"/t/app4")
urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8794/ctl",json.dumps({"rules":{"other":[{"sleep":660,"content":"late"}]}}).encode()))
from config.llm import make_config,build_chat_model
t=time.time(); r=build_chat_model(make_config("openrouter","","sk-AAAAAAAAAAAAAAAA-alice0000001")).invoke("hi")
print("answered",r.content,"after %.0fs"%(time.time()-t))
