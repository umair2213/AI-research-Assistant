import os, signal, subprocess, sys, time, json, urllib.request
D="/tmp/claude-1000/s/196745769850/scratchpad/agents/D"; F="http://127.0.0.1:8761"
def post(p, b): urllib.request.urlopen(urllib.request.Request(F+p, data=json.dumps(b).encode(), method="POST")).read()
for label, args, items, delay in [("Ctrl-C at prompt", [], [], 5), ("Ctrl-C during LLM call", ["topic"], [{"sleep": 25}], 6)]:
    post("/_reset", None); post("/_script", items)
    pr = subprocess.Popen([sys.executable, D+"/scripts/cli.py", *args], cwd=D+"/app", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    time.sleep(delay); t=time.time(); os.killpg(pr.pid, signal.SIGINT)
    try: out, err = pr.communicate(timeout=60)
    except subprocess.TimeoutExpired: pr.kill(); out, err = pr.communicate(); print("did not exit in 60s")
    err=err.decode(); print(f"== {label}: exit={pr.returncode} after {time.time()-t:.1f}s | traceback={'Traceback' in err} | frames={err.count(chr(10)+'  File')}")
    print("   stderr tail:", err.strip().splitlines()[-2:])
