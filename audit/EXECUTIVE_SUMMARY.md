# Executive Summary

**Verdict: NOT READY** for anyone other than a single trusted user, and that user can still lose work.

The application does its job on the normal path: it researches a topic, writes a report and lets the user edit it. It is a reasonable demonstration project. It is not "production-grade" as the README says.

## Main risks

1. **Open door.** There is no login, and by default the web page is reachable from the local network. Anyone who reaches it can spend the owner's API credits and read or delete all chats.
2. **Users are not separated.** API keys, research content and live progress can cross from one user to another.
3. **Work gets lost.** A topic such as "CI/CD", one failing source, a second browser tab or a page refresh can destroy a finished research run.
4. **Results can be wrong without warning.** The report can be replaced by "I have saved the report", or be empty or cut off, and still show as success. Academic paper search returns unrelated papers.
5. **It may not be working today.** All four research runs recorded in the local log failed on the provider's rate limit.

## Numbers

| | Shared use | Single local user |
|---|---|---|
| Critical | 1 | 0 |
| High | 12 | 6 |
| Medium | 22 | 21 |
| Low | 13 | 21 |

48 unique problems. 40 were re-confirmed by an independent validator, 7 were not re-run, and 1 comes from the log only.

## What to do first

1. Restrict the app to the local machine until access control exists.
2. Fix the run-destroying and wrong-report defects.
3. Separate users' data before sharing the app.
4. Add automated tests; a starting set is in `audit/tests/`.

## Limits of this audit

No live AI or search services were used, so answer quality, real speed and cost are unmeasured. No application code was changed.
