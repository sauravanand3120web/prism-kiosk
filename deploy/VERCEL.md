# The public demo on Vercel (ADR-0034)

Two Vercel projects on one Hobby account, both deploying from `main` on every push:

| project | root dir | what it is | public URL |
|---|---|---|---|
| `p-r-i-s-m` | `frontend/` | static page; `vercel.json` runs `scripts/vercel-build.mjs` → `dist/` | `https://p-r-i-s-m-psi.vercel.app` |
| `prism-api` | `backend/` | `Dockerfile.vercel` on the Container Runtime (scale-to-zero) | its project domain, e.g. `https://prism-api-….vercel.app` |

This is the **demo** host. The production target is still the single VPS in [`README.md`](README.md); nothing
here changes a threshold or a model, and rerank stays off.

## One-time setup

**1. The API project.** Vercel dashboard → *Add New → Project* → import this repo, then:
- *Root Directory* `backend`; *Framework Preset* **Container** — set it explicitly
  (`vercel project update prism-api --framework container`). It is only auto-selected when nothing else is: a project
  left on "Other" builds **nothing** in ~100 ms, reports *Ready*, and serves 404 (seen on the first deploy, 2026-11-06).
  With the preset set, the build uses `Dockerfile.vercel` in preference to the VPS `Dockerfile`.
- *Settings → Git → Ignored Build Step*: `git diff --quiet HEAD^ HEAD -- .` (builds only when `backend/` changed).
- *Environment Variables* (Production and Preview):

  | key | value | why |
  |---|---|---|
  | `PORT` | `8000` | the image runs as a non-root user, which cannot bind port 80 (Vercel's default) |
  | `PRISM_ALLOWED_ORIGINS` | `https://p-r-i-s-m-psi.vercel.app` | CORS: the page calls the API cross-origin |
  | `PRISM_DOCS_ENABLED` | `true` | serve `/docs` so the header's "API" link works |
  | `PRISM_CONTACT_EMAIL` | the owner's address (Production, *Sensitive*) | `mailto` in the User-Agent to OpenAlex (polite pool), arXiv and OA PDF hosts; never returned by the API |

  Platform constraints (body caps, wait budget, trusted proxy, one torch thread) are baked into
  `Dockerfile.vercel`, not set here.
- Deploy. The first build takes several minutes (CPU torch + the 470 MB model are baked into the image).
- *Settings → Domains*: the production domain Vercel assigns (or one you add, e.g. `prism-api.vercel.app` if free)
  is the **public** URL. Team-suffixed aliases (`…-harshals-projects-….vercel.app`) sit behind Vercel
  Authentication and will not work from the browser.

**2. The frontend project.** *Settings → Environment Variables* (Production and Preview):
`PRISM_API_BASE` = the API's public origin, no trailing slash, no path. Redeploy. The build **fails on purpose**
if this is missing — shipping without it is exactly the bug ADR-0034 fixes.

## Verify

```bash
API=https://<api-domain>
curl -fsS $API/health | jq '{status, model_loaded, limits, docs_url}'    # cold: allow ~30–60 s
curl -fsS -H "Origin: https://p-r-i-s-m-psi.vercel.app" -o /dev/null -D - $API/health | grep -i access-control-allow-origin
curl -fsS -X POST "$API/api/v1/check?wait=true" -F file=@e2e/fixtures/paper.txt -F references=@e2e/fixtures/ref.txt \
  | jq '{status, similarity: .result.overall.similarity_pct, matches: (.result.matches | length)}'
cd e2e && E2E_BASE_URL=https://p-r-i-s-m-psi.vercel.app/ node check_e2e.mjs                 # the real browser path
```

## What to expect

Measured on Hobby (1 vCPU) on 2026-11-06, `timings_ms` from the API:

| check | parse | retrieve | match | notes |
|---|---|---|---|---|
| e2e fixture paper + 1 reference (TXT) | <1 ms | — | ~0.5 s | browser round trip 8.1 s **from a cold container** |
| 1-page PDF + 1 reference | 11 ms | — | 1.6 s | |
| academic search, 2-paragraph paper | <1 ms | 7.1 s | **84.9 s** | dominated by embedding open-access full text |

Academic mode is the expensive path: the cost is the source corpus, which `PRISM_MAX_SOURCE_SENTENCES` (6 000) caps,
so it stays inside the 240 s wait for one check at a time. Two concurrent academic checks on one vCPU roughly
double it; past 240 s the API answers 202 and the page polls, which a scale-to-zero host does not guarantee.

- **Cold start** after 5 idle minutes: the container starts and loads the model. The page pings `/health` on load
  so this usually happens while the visitor picks files; the status line under the button says so.
- **4 MB** per check (paper + references): Vercel caps request bodies at 4.5 MB. The page reads the cap from
  `/health → limits` and refuses larger uploads before sending them.
- **Hobby allowance**: 4 active-CPU hours a month. A check costs seconds of CPU; a cold start costs ~10–20 s. When
  the allowance runs out, Vercel pauses the functions until the next cycle.
- **Re-checks** compare against the previous job only if it is still on the same instance. Set
  `PRISM_DATABASE_URL` (ADR-0029, e.g. a free Neon database) to make that reliable.
- **Logs**: `vercel logs <deployment-url>`; lines are JSON with `request_id` / `job_id`.
