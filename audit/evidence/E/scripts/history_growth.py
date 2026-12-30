"""Saved-chat file: worst-case size/time, corrupt-file handling, unwritable directory."""
import os, time, tempfile
from pathlib import Path
from common import *
import main

tmp = Path(tempfile.mkdtemp(dir=S + "/agents/E"))
main.SESSIONS_FILE = tmp / "history.json"
for words, versions in ((1500, 0), (1500, 20), (6000, 20)):
    rep = "word " * words
    h = [{"topic": f"t{i}", "report": rep, "log": ["<div>line</div>"] * 40, "chat": [], "versions": [rep] * versions} for i in range(50)]
    t = time.perf_counter(); main._save_sessions(h); s = time.perf_counter() - t
    t = time.perf_counter(); main._load_sessions(); l = time.perf_counter() - t
    print(f"50 chats x {words} words x {versions} undo versions: file={main.SESSIONS_FILE.stat().st_size/1e6:5.1f} MB save={s*1000:4.0f} ms load={l*1000:4.0f} ms")
main.SESSIONS_FILE.write_text('[{"topic": "keep me", "report": "important"}', encoding="utf-8")  # one byte short
loaded = main._load_sessions()
print("corrupt file -> loaded:", loaded)
main._save_sessions(loaded + [{"topic": "new", "report": "r"}])
print("after next save, 'keep me' still on disk:", "keep me" in main.SESSIONS_FILE.read_text())
blocker = tmp / "blocker"; blocker.write_text("x")
main.SESSIONS_FILE = blocker / "history.json"
main._save_sessions([{"topic": "a", "report": "b"}])
print("unwritable location -> _save_sessions returned without error or log line")
import shutil; shutil.rmtree(tmp)
