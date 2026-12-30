# QA Test Plan

QA agents did not write the fixes. They reproduce each original issue (audit evidence), test the fixed code,
and report PASS, FAIL, NEEDS MORE WORK, BLOCKED or NOT VERIFIABLE with evidence. Product code is not edited by QA.

| QA | Scope (#) | Method |
|---|---|---|
| QA 1: functional and regression | 1, 5, 11, 20, 21, 23, 25, 26, 27, 28, 33, 36, 37, 38, 39, 41 and all user journeys | Real browser, real CLI, fake LLM; maintained test suite in `tests/`; fresh install from the lock file |
| QA 2: security, failure and AI behaviour | 2, 3, 4, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17, 18, 19, 22, 24, 29, 30, 31, 32, 34, 40 | Fault injection, loopback attack canaries, concurrency, resource measurements against the audit baseline |

Baseline for comparison: the pre-change code in `../AI-research-Assistant-backup-20261229/worktree-before-remediation.tar`.

Not available: live LLM, Tavily, Brave, LangSmith. Anything that needs them is NOT VERIFIABLE, never PASS.
