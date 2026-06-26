"""Base62 encoding for short codes.

We turn the row's auto-increment integer id into a short string and back.
Using the database id as the source means codes are unique by construction
(no collision checks, no random retries) -- a clean, defensible design choice
you can explain in an interview.
"""

ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(ALPHABET)  # 62
_INDEX = {ch: i for i, ch in enumerate(ALPHABET)}


def encode(num: int) -> str:
    """Encode a non-negative integer to a base62 string."""
    if num < 0:
        raise ValueError("num must be non-negative")
    if num == 0:
        return ALPHABET[0]
    chars = []
    while num > 0:
        num, rem = divmod(num, BASE)
        chars.append(ALPHABET[rem])
    return "".join(reversed(chars))


def decode(code: str) -> int:
    """Decode a base62 string back to an integer. Raises ValueError on bad input."""
    if not code:
        raise ValueError("empty code")
    num = 0
    for ch in code:
        if ch not in _INDEX:
            raise ValueError(f"invalid character: {ch!r}")
        num = num * BASE + _INDEX[ch]
    return num
