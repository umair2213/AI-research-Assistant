# Security Revalidation

Verified by QA 2 (and QA 1 for sign-in) on loopback with attack canaries. No production system was touched.

| Audit risk | # | Result |
|---|---|---|
| Open, unauthenticated app | 1 | Localhost by default; optional shared password |
| Key, event and data leakage between sessions | 8, 9, 10, 24 | Nothing crossed in concurrent runs |
| Path traversal through report name | 4 | Blocked |
| SSRF (including redirects, DNS rebinding) | 12 | Blocked; no canary hits |
| Prompt injection | 13 | Reduced, **not eliminated** |
| Remote image loading | 30 | No off-app requests |
| Disabled CORS/XSRF | 31 | Flags removed |
| Tracing without notice | 32 | Notice matches behaviour |
| Secrets in logs | 40 | None found in fault-run logs |
| Denial of service by web page | 29, N1, N6 | Bounded |

## Residual risks
- One shared password, no user accounts or per-user data. Users behind one proxy share a sign-in slot.
- No TLS in the app; exposing it needs a reverse proxy with HTTPS and a password.
- Visible or class-hidden injected text still reaches the model.
- Dependency advisories remain in chromadb 1.5.9 (server side, not used here), orjson 3.13.0 and pillow 13.0.0, with no fixed version listed.
- `audit/` and `remediation/` describe vulnerabilities; review before pushing to a shared repository.
- The project `.env` was not read. If its keys were ever shared, rotate them.
