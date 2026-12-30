"""Scan every git object (all branches + unreachable) and the working tree (never .env) for secrets.
Prints only object / path / secret type / length. NEVER prints a value."""
import os, re, subprocess, sys
repo = sys.argv[1]
env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
git = lambda *a: subprocess.run(["git", "-C", repo, *a], capture_output=True, env=env, check=True).stdout
PAT = {
 "openai/openrouter key": rb"sk-(?:or-v1-|proj-|ant-)?[A-Za-z0-9_\-]{20,}",
 "tavily": rb"tvly-[A-Za-z0-9_\-]{16,}",
 "google api key": rb"AIza[0-9A-Za-z_\-]{30,}",
 "langsmith": rb"lsv2_(?:pt|sk)_[A-Za-z0-9_]{16,}",
 "brave key": rb"BSA[A-Za-z0-9_\-]{20,}",
 "aws": rb"AKIA[0-9A-Z]{16}",
 "github": rb"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}",
 "slack": rb"xox[abprs]-[A-Za-z0-9\-]{10,}",
 "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
 "jwt": rb"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
 "assigned secret": rb"(?i)(?:api[_-]?key|secret|token|password)[\"']?\s*[=:]\s*[\"']?([A-Za-z0-9_\-]{20,})",
}
PLACE = re.compile(rb"(?i)your|_here|xxxx|example|changeme|placeholder|dummy|fake|\.\.\.")
paths = {}
for line in git("rev-list", "--all", "--objects").decode(errors="replace").splitlines():
    sha, _, p = line.partition(" ")
    paths.setdefault(sha, p)
allobj = git("cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype) %(objectsize)").decode().split("\n")
counts = {"blob":0,"commit":0,"tag":0,"tree":0}; unreachable = 0; hits = []
for l in allobj:
    if not l: continue
    sha, typ, size = l.split(); counts[typ] += 1
    if sha not in paths: unreachable += 1
    if typ == "tree": continue
    data = git("cat-file", typ, sha)
    for name, pat in PAT.items():
        for m in re.finditer(pat, data):
            v = m.group(m.lastindex or 0)
            if PLACE.search(v): continue
            if name == "assigned secret" and not (re.search(rb"\d", v) and re.search(rb"[A-Za-z]", v)): continue
            hits.append((sha[:10], typ, paths.get(sha, "<unreachable>"), name, len(v), data[:m.start()].count(b"\n")+1))
print("objects:", counts, "unreachable:", unreachable)
print("history hits:", len(hits))
for h in hits: print("  obj=%s %s path=%s type=%s value_len=%d line=%d" % h)
wt = []
for root, dirs, files in os.walk(repo):
    dirs[:] = [d for d in dirs if d not in (".git", "audit")]
    for f in files:
        if f == ".env" or f.startswith(".env."): continue
        p = os.path.join(root, f)
        data = open(p, "rb").read()
        for name, pat in PAT.items():
            for m in re.finditer(pat, data):
                v = m.group(m.lastindex or 0)
                if PLACE.search(v): continue
                if name == "assigned secret" and not (re.search(rb"\d", v) and re.search(rb"[A-Za-z]", v)): continue
                wt.append((os.path.relpath(p, repo), name, len(v), data[:m.start()].count(b"\n")+1))
print("working tree (excluding .env*) hits:", len(wt))
for h in wt[:60]: print("  path=%s type=%s value_len=%d line=%d" % h)
