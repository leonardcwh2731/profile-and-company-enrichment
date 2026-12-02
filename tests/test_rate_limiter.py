from __future__ import annotations

import threading

import pytest

from profile_enrichment.rate_limiter import TokenBucket


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_bucket_allows_burst_up_to_rate_then_refuses():
    clock = FakeClock()
    bucket = TokenBucket(rate=5, period=60, clock=clock, sleep=clock.sleep)
    assert all(bucket.try_acquire() for _ in range(5))
    assert not bucket.try_acquire()


def test_bucket_refills_at_rate_per_period():
    clock = FakeClock()
    bucket = TokenBucket(rate=300, period=60, clock=clock, sleep=clock.sleep)
    for _ in range(300):
        bucket.acquire()
    clock.now += 1.0  # 300/min = 5 tokens per second
    assert sum(bucket.try_acquire() for _ in range(10)) == 5


def test_acquire_blocks_by_sleeping_until_a_token_frees():
    clock = FakeClock()
    bucket = TokenBucket(rate=2, period=1, clock=clock, sleep=clock.sleep)
    for _ in range(3):
        bucket.acquire()
    assert clock.now == pytest.approx(0.5)


def test_bucket_is_shared_safely_across_threads():
    clock = FakeClock()
    bucket = TokenBucket(rate=100, period=60, clock=clock, sleep=clock.sleep)
    taken = []

    def worker():
        for _ in range(50):
            taken.append(bucket.try_acquire())

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(taken) == 100


def test_invalid_rate_rejected():
    with pytest.raises(ValueError):
        TokenBucket(rate=0)
