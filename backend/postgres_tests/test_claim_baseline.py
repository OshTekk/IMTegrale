"""Opt-in local measurements; no timing assertions or production extrapolation."""

import json
import os
import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from statistics import median
from threading import Barrier
from time import perf_counter

import pytest
from app.database import SessionLocal, engine
from app.services.jobs import claim_job, enqueue_job, finish_job
from sqlalchemy import text


@pytest.mark.skipif(os.environ.get("IMTEGRALE_CLAIM_BASELINE") != "1", reason="opt-in local baseline")
@pytest.mark.parametrize("workers", [1, 4])
def test_claim_baseline(workers: int) -> None:
    samples = 200
    now = datetime(2099, 6, 1, tzinfo=UTC)
    with SessionLocal() as session:
        for index in range(samples):
            enqueue_job(
                session,
                kind="calendar",
                idempotency_key=f"baseline-{index}",
                account_id=None,
                payload={},
                available_at=now,
            )
        session.commit()
    # Warm each connection, then release workers together. Setup is excluded.
    barrier = Barrier(workers)

    def consume():
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        barrier.wait(timeout=5)
        started = perf_counter()
        measurements = []
        while True:
            before = perf_counter()
            claim = claim_job("calendar", now=now)
            elapsed = perf_counter() - before
            if claim is None:
                break
            measurements.append((claim.id, elapsed))
            assert finish_job(claim, success=True, now=now)
        return started, perf_counter(), measurements

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda _: consume(), range(workers)))
    measurements = [item for _, _, items in results for item in items]
    assert len(measurements) == samples
    assert len({identity for identity, _ in measurements}) == samples
    latencies = sorted(elapsed * 1000 for _, elapsed in measurements)
    duration = max(end for _, end, _ in results) - min(start for start, _, _ in results)
    with engine.connect() as connection:
        postgres = connection.scalar(text("SHOW server_version"))
        durability = {
            key: connection.scalar(text(f"SHOW {key}"))
            for key in ("fsync", "synchronous_commit", "full_page_writes")
        }
    print(
        "\nCLAIM_BASELINE="
        + json.dumps(
            {
                "postgres": postgres,
                "python": platform.python_version(),
                "platform": platform.platform(),
                "workers": workers,
                "samples": samples,
                "claim_p50_ms": round(median(latencies), 3),
                "claim_p95_ms": round(latencies[int(samples * 0.95) - 1], 3),
                "claim_p99_ms": round(latencies[int(samples * 0.99) - 1], 3),
                "claim_and_ack_jobs_per_second": round(samples / duration, 2),
                "duration_seconds": round(duration, 3),
                "durability": durability,
            },
            sort_keys=True,
        )
    )
