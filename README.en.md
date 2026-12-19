# BKTI

A personality quiz built for students of a university department: 21 questions across three dimensions
(communication, expertise, habits). Each result is one of several "personality types", shown with a radar chart
and a live ranking of all results.

> Vietnamese version: [README.md](README.md)

- **Frontend:** React 19, TypeScript, Vite, served by nginx.
- **Backend:** FastAPI (async), SQLModel, PostgreSQL 16.
- **Runtime:** Docker Compose (nginx → backend → Postgres).

```
Browser ──▶ nginx :8080 ──/api──▶ FastAPI :8000 (1 worker) ──▶ PostgreSQL
              │                        │
              └─ static files (React)  ├─ rate limit: 5 submissions / minute / IP (SlowAPI)
                                       └─ temporary IP ban (10 min) after 5 rate-limit violations
```

The app is deployed and used by real students. This repository's hardening work (rate limiting, validation, tests,
CI, load testing) was done on top of an existing deployment; deployment itself is handled by another team member.

## Engineering highlights

- **Rate limiting that cannot be bypassed with forged headers.** The client IP is taken from `X-Forwarded-For` at the
  position written by our own proxy (`TRUSTED_PROXY_HOPS`); anything the client prepends is ignored. `X-Client-ID` is
  never trusted. uvicorn's own proxy-header handling is disabled (`--no-proxy-headers`) because it rewrites the socket IP
  from `X-Forwarded-For` before application code runs. This was found by testing against a real server, not by the unit tests.
  Design history, rejected alternatives and trade-offs: [`docs/security-hardening-log.md`](docs/security-hardening-log.md).
- **Fail-fast configuration.** In production the app refuses to start unless `TRUSTED_PROXY_HOPS` is set explicitly:
  forgetting it behind a proxy would make all users share one IP and get the whole site banned.
- **Strict input validation.** A submission must answer exactly the 21 known questions, each answer must belong to its
  question, and ids must be integers; anything else returns 422. Scoring is a pure function
  (`backend/app/scoring.py`) pinned against the previous algorithm with randomized tests.
- **Tests and CI.** 47 tests (`backend/tests/`) run in GitHub Actions together with lint, build, `pip-audit`,
  `npm audit` and Trivy. Key tests were checked by temporarily breaking the code (mutation checks) to make sure they fail.
- **Load testing with k6** (`loadtest/`). Result on a dev machine (WSL2, Docker Compose, 1 worker, k6 on the same machine):
  100 new users per second with p95 = 16 ms and 0 errors; failures start around 120–140 new users per second because the
  DB connection pool (10 + 5) is exhausted. Measured traffic is far below that limit, so no tuning was done.
  Details and caveats: section 7 of the log.
- **Container hygiene.** Pinned dependency versions (an unpinned SQLAlchemy 2.1 upgrade had silently changed the default
  DB driver and broken seeding) and a non-root container user.

## Backend environment variables

| Variable | Required | Meaning |
|---|---|---|
| `DATABASE_URL` | yes | PostgreSQL connection string |
| `ENVIRONMENT` | no | `development` (default) or `production` (disables `/docs`, requires `TRUSTED_PROXY_HOPS`) |
| `TRUSTED_PROXY_HOPS` | **yes in `production`** | Number of trusted proxies in front of the app: `0` locally, `1` behind nginx or Render. A wrong value either locks the whole site or allows IP spoofing |

The backend must run with **one worker** (ban state is in memory) and with `--no-proxy-headers`.

## Deploying (checklist)

1. Set `ENVIRONMENT=production` and `TRUSTED_PROXY_HOPS=1`.
2. Start command includes `--workers 1 --no-proxy-headers` (already true when using the Dockerfile).
3. After deploying, submit once from a phone on mobile data and check the log line `[CLIENT]: <ip>`. If it is your IP, the
   value is right; if you see a proxy-looking IP, try `TRUSTED_PROXY_HOPS=2`. The hosting provider does not document the hop count.

## Run with Docker

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m app.seed_data
```

Open `http://localhost:8080` (change with `FRONTEND_PORT` in `.env`).

> **Warning:** `python -m app.seed_data` **wipes all tables** before loading the CSV data, including the ranking.
> Run it only on a throwaway environment.

## Run the tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q
```

Load test instructions: [`loadtest/README.md`](loadtest/README.md).

## Known open issue

`backend/app/data/answer.csv` has `trait_code` values that disagree with the odd/even rule actually used for scoring
(dimension 3 and questions 14–15). Scoring was deliberately left unchanged until the question authors confirm the intended
mapping; see section 4 of the log.
