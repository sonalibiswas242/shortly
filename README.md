# Shortly — Distributed URL Shortener

A compact, production-shaped URL shortener demonstrating core backend and
systems-design patterns: a REST API, a relational source of truth, a cache-aside
read path, per-IP rate limiting, containerized deployment, and load testing.

**Stack:** Python · FastAPI · PostgreSQL · Redis · Docker · Locust

## How it works

```
POST /api/shorten       ->  INSERT into Postgres  ->  code = base62(row id)  ->  warm Redis
                            (or a custom alias, if one is provided)
GET  /{code}            ->  Redis hit? redirect.  Miss? Postgres -> warm Redis -> 307 redirect
GET  /api/stats/{code}  ->  click count + metadata
```

### Design decisions

- **Codes are the base62 of the database id.** Because ids are unique, codes
  never collide — no random generation and no retry-on-collision loop.
- **Cache-aside with Redis** keeps the hot redirect path off Postgres. Misses
  fall back to Postgres and re-warm the cache.
- **Custom aliases** (`{"url": "...", "alias": "mylink"}` -> `/mylink`) enforce
  uniqueness with a Postgres `UNIQUE` constraint and an atomic INSERT that
  returns `409` if the alias is taken — avoiding the race condition a
  check-then-insert would have.
- **Per-IP rate limiting** (fixed-window, Redis-backed) returns `429` when a
  client exceeds its budget. See `app/ratelimit.py` for the trade-off versus a
  token-bucket or sliding-window approach, and the fail-open behavior on Redis
  errors.
- **Connection pools** (Postgres + Redis) are opened once at startup via
  FastAPI's lifespan, not per request.

**Known limitation:** an alias that is coincidentally a valid base62 string can
overlap an auto-generated code. A production system would namespace the two
(e.g., a reserved prefix or separate tables).

## Run it

```bash
cp .env.example .env
docker compose up --build
# API at http://localhost:8000  -  interactive docs at http://localhost:8000/docs
```

Try it:

```bash
# create a short link
curl -X POST localhost:8000/api/shorten -H 'content-type: application/json' \
  -d '{"url": "https://www.google.com"}'
# -> {"code":"1","short_url":"http://localhost:8000/1","long_url":"https://www.google.com/"}

# create one with a custom alias
curl -X POST localhost:8000/api/shorten -H 'content-type: application/json' \
  -d '{"url": "https://www.google.com", "alias": "mylink"}'

curl -i localhost:8000/mylink        # 307 redirect
curl localhost:8000/api/stats/mylink # {"clicks": 1, ...}
```

## Tests

```bash
pip install pytest
pytest
```

## Load testing

```bash
pip install locust
locust -f loadtest/locustfile.py --host http://localhost:8000
# open http://localhost:8089, choose users + spawn rate, and run
```

The traffic mix is read-heavy (9 redirects per create), which exercises the
Redis cache. Locust reports throughput (req/s) and p50/p95/p99 latency.

## Roadmap

- Batched click counting (buffer in Redis, flush to Postgres) to reduce
  write pressure on the redirect path.
- Token-bucket or sliding-window rate limiting.
- Optional deployment (Render + Neon + Upstash free tiers).

## Project layout

```
app/
  main.py        FastAPI app, routes, rate-limit middleware
  shortcode.py   base62 encode/decode
  ratelimit.py   Redis fixed-window rate limiter
  config.py      env-based settings
  schemas.py     request/response models
loadtest/        Locust load test
tests/           unit tests
```
