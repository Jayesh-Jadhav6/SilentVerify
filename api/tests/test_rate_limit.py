from app.rate_limit import RateLimiter


def test_window_slides():
    now = [0.0]
    limiter = RateLimiter(limit=2, window_s=60, clock=lambda: now[0])
    assert limiter.allow("ip") and limiter.allow("ip")
    assert not limiter.allow("ip")
    now[0] = 60.0
    assert limiter.allow("ip")
