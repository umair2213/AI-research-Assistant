# Performance and Scalability Report

All numbers use a fake LLM and embeddings on a shared 8-core workstation, so they measure the application's own overhead only. No traffic requirements exist; the load profiles are assumptions. Evidence: `evidence/E/REPORT.md`. The validator did not re-measure the performance numbers.

| Test | Result |
|---|---|
| Startup | `import main` 2.5 s, about 140 MB; health endpoint up in about 1 s |
| Overhead per run | about 0.16 s (first run 2.5 s) |
| 1, 4, 8, 16 concurrent runs, warm, 1 s per LLM call | All succeeded; 5.3 to 5.9 s wall; peak 209 MB; 22 threads |
| Cold start, 2 runs together | Both failed (F-23) |
| 100 sequential runs | No thread or handle leak; memory 201 to 250 MB, plateau not established |
| Vector store 1k / 5k / 20k chunks | 23 / 83 / 309 MB disk; query 2.5 to 3.7 ms |
| 5 MB and 20 MB page | +107 and +427 MB memory (F-20) |
| Looping agent | 26 calls, 2.4 million prompt characters, then discarded (F-24) |

## Bottlenecks

The provider dominates real run time. Application-side risks are retry storms (F-11), untrimmed history (F-25), unbounded fetches (F-20) and no timeouts (F-10).

## Overload behaviour

There is no concurrency limit, queue, rate limit or admission control. Each run is an unmanaged daemon thread. Provider rate limits produce up to 15 requests per call.

## Not performed

| Test type | Reason |
|---|---|
| Stress and capacity to failure | Shared workstation; fake provider would not give meaningful limits |
| Spike | Covered only by the 16-run burst |
| Endurance or soak | Only 100 sequential runs; no multi-hour test |
| p50, p95, p99 latency and requests per second | Not meaningful without a live provider or a request API |
| CPU profiling | Not done |

For shared use, define expected concurrent users first, then add a run limit and per-user quota and repeat these tests.
