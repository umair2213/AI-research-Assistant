# AI Reliability Report

Tested against a fake model: this shows how the application handles model behaviour, **not** how often real models behave that way. Evidence: `evidence/B/REPORT.md`, `evidence/C/REPORT.md`.

## Model integration

| Item | State |
|---|---|
| Providers | OpenRouter (default), OpenAI, Gemini, Anthropic |
| Fallback model or provider | None |
| Structured output | Only the editor's two XML tags, loosely parsed |
| Final answer validation | None (F-12) |
| Timeouts | None (F-10) |
| Token or cost budget | None (F-25) |
| Loop bounds | Global recursion limit 50 only, about 22 shared tool rounds (F-24) |
| Evaluation dataset | None |

## Main problems

- **Wrong output accepted:** F-12, F-13, F-15, F-27.
- **Provider broken:** F-14 (Anthropic default), F-48 (default free model rate limited in the local log).
- **Grounding:** arXiv noise (F-22); URLs lost, model prose indexed as sources (F-05); retrieval is optional and mixes runs (F-04).
- **Tool execution:** errors are fatal (F-06); no approval or restriction on side-effect tools (F-17).
- **Waste:** supervisor call does nothing (F-46).

## RAG

Duplicates crowd out results: with identical source text researched repeatedly, distinct texts in the top 8 fell 6, 5, 3, 1 over runs 1, 2, 5, 10. There is no relevance threshold, metadata filter or deletion. Retrieval quality with real embeddings is not tested.

## Fallback recommendation

First fix retries and timeouts. Then allow one optional second model for rate limits and 5xx errors, with its own timeout, no chaining back, and the model name shown on the report. If embeddings fail, write the report from tool results directly.

## Not measured

Accuracy, hallucination rate, consistency, latency, token use and cost per request. Measuring them needs paid calls and a topic set with reference answers. A minimum evaluation: 20 fixed topics, check that every reference URL was actually fetched, required headings exist, and a human grades factual claims.
