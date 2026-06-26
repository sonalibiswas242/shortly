from app import shortcode


def test_roundtrip():
    for n in [0, 1, 61, 62, 12345, 10**9]:
        assert shortcode.decode(shortcode.encode(n)) == n


def test_encode_zero():
    assert shortcode.encode(0) == "0"


def test_decode_rejects_bad_chars():
    import pytest
    with pytest.raises(ValueError):
        shortcode.decode("abc!def")
