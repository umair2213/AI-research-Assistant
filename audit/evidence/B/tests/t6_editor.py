"""Editor parsing, truncation, link extraction, failure behaviour."""
import threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from common import *
from agents.report_editor import edit_report, extract_urls, _parse

OLD = "# Report\n\n## A\n" + "alpha " * 200 + "\n\n## B\nbeta\n\n## References\n- x"

def ed(content, label, instr="shorten section A", **kw):
    script({"editor": [dict({"content": content}, **kw)]})
    try:
        r = edit_report(OLD, instr)
        print(f"[{label}]\n   ACCEPTED summary={r['summary'][:60]!r}\n   old_len={len(OLD)} new_len={len(r['report'])} report={r['report'][:110]!r}")
    except Exception as e:
        print(f"[{label}]\n   rejected {type(e).__name__}: {str(e)[:120]}")

ed("<summary>Shortened A.</summary>\n<report>\n# Report\n\n## A\nshort al", "E1 truncated at output limit (finish_reason=length)", finish_reason="length")
ed("<summary>ok</summary>\n<report>\n[... rest of the report unchanged ...]\n</report>", "E2 placeholder instead of the report")
ed("<summary>ok</summary>\n<report>\n# XML guide\nClose it with </report> like so.\n\n## More\ntext\n</report>", "E3 report text contains </report>")
ed("<summary>I rewrote the <report> intro.</summary>\n<report>\n# Report\nfull\n</report>", "E4 summary mentions <report>")
ed("<summary>ok</summary>\n<report>\n```markdown\n# Report\nbody\n```\n</report>", "E5 code-fenced report")
ed("# Report\n\n## A\nshort\n", "E6 no tags at all")
ed("<summary>Cannot do that</summary>\n<report>\nI am unable to comply with this request.\n</report>", "E7 refusal inside tags")
ed("", "E8 empty completion")
ed("<Summary>ok</Summary>\n<Report>\n# Report\n</Report>", "E9 capitalised tags")

print("== URL extraction ==")
for t in ["see https://en.wikipedia.org/wiki/Mercury_(planet) please",
          "add https://a.example/1 https://a.example/2 https://a.example/3 https://a.example/4 https://a.example/5 https://a.example/6 https://a.example/7",
          "(source: https://a.example/x?y=1).", "https://example.com/a。 and HTTPS://EXAMPLE.COM/b"]:
    print("  ", t[:60], "->", extract_urls(t))

class P(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body, ct = {"/pdf": (b"%PDF-1.7\n1 0 obj<</Filter/FlateDecode>>stream\n\x78\x9c\x01\x02\xff\xfe\x00 endstream", "application/pdf"),
                    "/js": (b"<html><body><div id=root></div><script>app()</script></body></html>", "text/html")}[self.path]
        self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = ThreadingHTTPServer(("127.0.0.1", 0), P); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
print("== link sources ==")
script({"editor": [{"content": "<summary>ok</summary><report># r</report>"}]})
r = edit_report(OLD, f"add {base}/pdf and {base}/js")
print("   links:", [(u.rsplit('/',1)[1], ok) for u, ok in r["links"]])
prompt = chat_reqs()[-1]["body"]["messages"][-1]["content"]
print("   source section:", repr(prompt[prompt.index("## Source material"):][:420]))
script({"editor": [{"status": 429, "loop": True}]}); t = time.time()
try: edit_report(OLD, "x")
except Exception as e: print(f"== persistent 429 == {type(e).__name__} after {time.time()-t:.1f}s, editor HTTP attempts={roles().get('editor')}")
