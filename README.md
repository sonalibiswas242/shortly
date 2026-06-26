# Shortly — Distributed URL Shortener

A small, production-shaped URL shortener built to demonstrate core backend and
systems-design skills: a REST API, a relational source of truth, a cache-aside
layer for the hot read path, containerized deployment, and load testing.

**Stack:** Python · FastAPI · PostgreSQL · Redis · Docker · Locust

## How it works

```
POST /api/shorten   →  INSERT into Postgres  →  code = base62(row id)  →  warm Redis
                       (or a custom alias, if you pass one)
GET  /{code}        →  Redis hit? redirect.  miss? Postgres → warm Redis → redirect (307)
GET  /api/stats/{code}  →  click count + metadata
```

Custom aliases: pass `{"url": "...", "alias": "mylink"}` to get `/mylink`. Uniqueness
is enforced by a `UNIQUE` constraint in Postgres (an atomic INSERT that fails with
409 if taken) rather than a check-then-insert, which would have a race condition.
Known limitation worth mentioning in an interview: an alias that happens to be a
valid base62 string could in rare cases overlap an auto-generated code; a production
system would namespace the two (e.g., a prefix or separate tables).

Design choices worth knowing (you'll be asked):
- **Codes come from the database id**, base62-encoded. Because ids are unique,
  codes never collide — no random generation, no retry-on-collision loop.
- **Cache-aside with Redis** keeps the redirect path off Postgres for hot links.
- **Per-IP rate limiting** (fixed-window, Redis-backed) returns HTTP 429 when a
  client exceeds its budget. See `app/ratelimit.py` for the tradeoff vs. a
  token bucket / sliding window — a good thing to be able to discuss.
- **Connection pools** (Postgres + Redis) are opened once at startup via FastAPI's
  lifespan, not per request.

## Run it

```bash
cp .env.example .env
docker compose up --build
# API at http://localhost:8000  ·  interactive docs at http://localhost:8000/docs
```

Try it:
```bash
curl -X POST localhost:8000/api/shorten -H 'content-type: application/json' \
  -d '{"url": "https://www.google.com"}'
# → {"code":"1","short_url":"http://localhost:8000/1","long_url":"https://www.google.com/"}

curl -i localhost:8000/1            # 307 redirect
curl localhost:8000/api/stats/1     # {"clicks": 1, ...}
```

## Tests

```bash
pip install pytest
pytest
```

## Load test (this is where your resume numbers come from)

```bash
pip install locust
locust -f loadtest/locustfile.py --host http://localhost:8000
# open http://localhost:8089, choose users + spawn rate, run, read the report
```

Record the **requests/sec** and **p95 / p99 latency** Locust reports. Those are
real, measured, and defensible — use *those* numbers, not made-up ones.

## Your turn (build these to make it genuinely yours)

Rate limiting and custom aliases are already implemented. These are left for you —
each is a great interview talking point:

1. **Batched click counting** — increment a Redis counter on each redirect and
   flush to Postgres periodically, instead of an UPDATE on every request. (This is
   also what would lower the p99 latency you measured.)
2. **Upgrade the rate limiter** — swap the fixed-window counter for a token
   bucket or sliding window (the tradeoff is documented in `app/ratelimit.py`).
3. **Deploy it (optional, and keep it free)** — Fly.io no longer has a free tier
   (trial only), so use **Render's** free web service + **Neon** (free Postgres)
   + **Upstash** (free Redis). A live URL is a nice bonus, but the repo and your
   load-test numbers matter more.

## Draft resume bullets (fill in YOUR measured numbers)

> **Shortly — Distributed URL Shortener** · Python, FastAPI, Postgres, Redis, Docker
> - Built a horizontally-scalable URL shortener with a cache-aside Redis layer
>   over Postgres and per-IP rate limiting, serving redirects at **[p99]ms** under load.
> - Load-tested with Locust to **[N] req/s** on **[your setup]**; containerized
>   with Docker Compose and deployed to **[platform]**.
