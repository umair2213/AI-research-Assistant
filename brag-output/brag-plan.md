# brag-plan — AI Research Assistant

**One-liner:** Type a topic; a team of four agents researches it, indexes the sources, writes a structured report, and you edit it by chat.
**Angle:** "Topic in, report out — then just ask for changes." Calm, elegant, polished.
**Tone:** polished · landscape 1920×1080 · 30fps · 20s (600 frames) · 96 BPM (beat = 0.625s, 32 beats), every cut on a beat.
**Identity (from main.py APP_CSS, reused verbatim):** indigo #3B3590 / deep #2E2A78, chip #DDE3F5, lavender canvas #E1E5F3 → #DDE2F2, white cards with soft indigo shadows, pill inputs, `ara-hero`, `ara-stepper`, `ara-log`, `ara-chip`, `ara-stat`, chat bubbles, pill buttons.
**Privacy:** fictional topic "Solar energy storage trends", fictional link example.com. No sessions/, output/, chroma_db/, logs/, .env, keys, paths or personal data are read or shown.

## Storyboard
| # | Time | Beats | Scene | Caption |
|---|---|---|---|---|
| 1 | 0.00–3.13 | 5 | Hook: hero banner + chat pill typing "Solar energy storage trends", send | "Start with a topic." |
| 2 | 3.13–8.13 | 8 | Live Agent activity stepper: Supervisor → Researcher → RAG Indexer → Reporter; source chips (Web search, ArXiv, Wikipedia, Brave) light up in turn, log lines stream, "Indexed in ChromaDB" | "Four agents. One pipeline." |
| 3 | 8.13–11.88 | 6 | Structured Markdown report card writes in, topic chip + stat tiles | "A structured report." |
| 4 | 11.88–16.88 | 8 | Chat edit: "Remove the Costs section" (section collapses), "Add details from example.com/storage-brief" (new section appears), Undo + Download buttons (Undo clicked once) | "Then edit it by chatting." |
| 5 | 16.88–20.00 | 5 | Outro: big hero "AI Research Assistant", pills Web + ArXiv · ChromaDB RAG · Structured report | "From topic to report. Edit by chat." |

Transitions: dip through the lavender background (old out ~0.25s, new in with a soft rise), landing on beats.
Sound: A-minor soft pad + gentle pluck arpeggio on 8ths + muted kick/hat, soft ticks on typing/steps, a bell on "done" — one beat grid from frame 0, effects under the music.
Readability: every caption/line held ≥0.3s/word after fully in.
