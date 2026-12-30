"""Chroma store size/latency/RSS as it grows (1536-dim random vectors, ~900-char docs)."""
import os, random, shutil, sys, time
import chromadb

def rss():
    return int([l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1]) / 1024
def du(p):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(p) for f in fs) / 1e6

path = "growth_db"
shutil.rmtree(path, ignore_errors=True)
c = chromadb.PersistentClient(path=path).get_or_create_collection("growth")
r = random.Random(1)
total = 0
for target in (1000, 5000, 20000):
    while total < target:
        n = min(500, target - total)
        c.add(ids=[f"i{total+i}" for i in range(n)],
              embeddings=[[r.uniform(-1, 1) for _ in range(1536)] for _ in range(n)],
              documents=[("research text %d " % (total + i)) * 55 for i in range(n)],
              metadatas=[{"source": "s"}] * n)
        total += n
    q = [r.uniform(-1, 1) for _ in range(1536)]
    t = time.perf_counter()
    for _ in range(20):
        c.query(query_embeddings=[q], n_results=8)
    print(f"chunks={total:6d} disk={du(path):7.1f} MB  rss={rss():6.0f} MB  query={(time.perf_counter()-t)/20*1000:.1f} ms")
shutil.rmtree(path)
