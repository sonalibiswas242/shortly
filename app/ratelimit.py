"""Fixed-window rate limiter backed by Redis.

We count requests per client IP inside a fixed time window using a single
atomic Redis INCR. The window is encoded into the key (time // window), so the
counter resets naturally when the key expires -- no background cleanup needed.

Tradeoff worth knowing (good interview answer): a *fixed* window allows a burst
at the boundary -- a client can send `limit` requests at the very end of one
window and `limit` more at the start of the next, i.e. up to 2x for a moment.
A sliding-window log or a token-bucket smooths that out at the cost of more
state. Fixed-window is chosen here for simplicity and O(1) cost per request.

We also FAIL OPEN: if Redis is unreachable we allow the request rather than
reject it, prioritizing availability of the redirect path over strict limiting.
"""

import time

from redis.asyncio import Redis


async def check_rate_limit(redis: Redis, identifier: str, limit: int, window_seconds: int) -> bool:
    """Return True if this request is allowed, False if the limit is exceeded."""
    bucket = int(time.time()) // window_seconds
    key = f"rl:{identifier}:{bucket}"
    try:
        count = await redis.incr(key)
        if count == 1:
            # First hit in this window -> set the TTL so the key cleans itself up.
            await redis.expire(key, window_seconds)
        return count <= limit
    except Exception:
        # Redis down -> fail open (allow). Deliberate availability-over-strictness choice.
        return True
