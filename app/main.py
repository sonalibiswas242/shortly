"""Shortly -- a small distributed URL shortener.

Design at a glance:
  - Postgres is the source of truth (BIGSERIAL id -> long_url).
  - A short code is just the base62 of that id, so codes never collide.
  - Redis sits in front as a cache-aside layer for the hot read path
    (the redirect), so most lookups never touch the database.

Read path  (GET /{code}):   Redis -> (miss) Postgres -> warm Redis -> 307 redirect
Write path (POST /shorten):  Postgres INSERT -> base62(id) -> warm Redis
"""

from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from redis.asyncio import Redis

from . import shortcode
from .config import settings
from .ratelimit import check_rate_limit
from .schemas import ShortenRequest, ShortenResponse, StatsResponse

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id         BIGSERIAL PRIMARY KEY,
    long_url   TEXT        NOT NULL,
    alias      TEXT        UNIQUE,
    clicks     BIGINT      NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open shared connection pools once, on startup.
    app.state.db = await asyncpg.create_pool(settings.database_url, min_size=2, max_size=10)
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    async with app.state.db.acquire() as conn:
        await conn.execute(SCHEMA)
    yield
    # Clean shutdown.
    await app.state.db.close()
    await app.state.redis.aclose()


app = FastAPI(title="Shortly", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Reject clients that exceed the per-IP request budget with HTTP 429."""
    if request.url.path == "/healthz":  # never throttle health checks
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    allowed = await check_rate_limit(
        request.app.state.redis, client_ip, settings.rate_limit, settings.rate_window
    )
    if not allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "rate limit exceeded"},
            headers={"Retry-After": str(settings.rate_window)},
        )
    return await call_next(request)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/api/shorten", response_model=ShortenResponse)
async def shorten(body: ShortenRequest, request: Request):
    db: asyncpg.Pool = request.app.state.db
    redis: Redis = request.app.state.redis
    long_url = str(body.url)

    if body.alias:
        # Custom alias path: let Postgres' UNIQUE constraint enforce uniqueness
        # atomically, instead of a check-then-insert (which would race).
        try:
            await db.execute(
                "INSERT INTO links (long_url, alias) VALUES ($1, $2)", long_url, body.alias
            )
        except asyncpg.UniqueViolationError:
            raise HTTPException(status_code=409, detail="alias already taken")
        code = body.alias
    else:
        # Default path: code is the base62 of the row id (never collides).
        row = await db.fetchrow("INSERT INTO links (long_url) VALUES ($1) RETURNING id", long_url)
        code = shortcode.encode(row["id"])

    # Warm the cache so the first redirect is already a cache hit.
    await redis.set(f"link:{code}", long_url, ex=settings.cache_ttl)

    return ShortenResponse(
        code=code,
        short_url=f"{settings.base_url}/{code}",
        long_url=long_url,
    )


@app.get("/api/stats/{code}", response_model=StatsResponse)
async def stats(code: str, request: Request):
    # The code may be an id-derived base62 code OR a custom alias.
    try:
        link_id = shortcode.decode(code)
    except ValueError:
        link_id = None

    if link_id is not None:
        row = await request.app.state.db.fetchrow(
            "SELECT long_url, clicks, created_at FROM links WHERE id = $1 OR alias = $2",
            link_id,
            code,
        )
    else:
        row = await request.app.state.db.fetchrow(
            "SELECT long_url, clicks, created_at FROM links WHERE alias = $1", code
        )
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")

    return StatsResponse(
        code=code,
        long_url=row["long_url"],
        clicks=row["clicks"],
        created_at=row["created_at"].isoformat(),
    )


# NOTE: declare the catch-all redirect LAST so it doesn't shadow /healthz or /api/*.
@app.get("/{code}")
async def redirect(code: str, request: Request):
    redis: Redis = request.app.state.redis
    db: asyncpg.Pool = request.app.state.db

    # The code could be an id-derived base62 code OR a custom alias.
    # Try to decode it as base62; if that fails, it's an alias (link_id stays None).
    try:
        link_id = shortcode.decode(code)
    except ValueError:
        link_id = None

    cache_key = f"link:{code}"
    long_url = await redis.get(cache_key)

    if long_url is None:  # cache miss -> fall back to Postgres
        if link_id is not None:
            row = await db.fetchrow(
                "SELECT long_url FROM links WHERE id = $1 OR alias = $2", link_id, code
            )
        else:
            row = await db.fetchrow("SELECT long_url FROM links WHERE alias = $1", code)

        if row is None:
            raise HTTPException(status_code=404, detail="Not found")
        long_url = row["long_url"]
        await redis.set(cache_key, long_url, ex=settings.cache_ttl)

    # Count the click. Matches on id (if the code decoded) or the alias.
    if link_id is not None:
        await db.execute(
            "UPDATE links SET clicks = clicks + 1 WHERE id = $1 OR alias = $2", link_id, code
        )
    else:
        await db.execute("UPDATE links SET clicks = clicks + 1 WHERE alias = $1", code)

    return RedirectResponse(url=long_url, status_code=307)


# ---------------------------------------------------------------------------
# YOUR TURN (good interview talking points -- implement these yourself):
#   1) Async click counting: push clicks to a Redis counter and flush in batches
#      instead of an UPDATE on every redirect (less DB write pressure at scale).
#   2) Upgrade the rate limiter from fixed-window to a token bucket or sliding
#      window (see app/ratelimit.py for the tradeoff this fixes).
# ---------------------------------------------------------------------------
