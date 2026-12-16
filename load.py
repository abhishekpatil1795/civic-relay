"""Run on a disposable deployment. Writes labelled sample records."""

import concurrent.futures
import json
import math
import statistics
import time

from demo import client, samples, submit

data = [x for x, _, _ in samples()]
with client() as c, concurrent.futures.ThreadPoolExecutor(6) as pool:
    start = time.perf_counter()
    jobs = [pool.submit(submit, c, item) for item in data]
    concurrent.futures.wait(jobs)
    elapsed = time.perf_counter() - start
    times = sorted(j.result()[1] for j in jobs if not j.exception())
    print(
        json.dumps(
            dict(
                concurrency=6,
                success=len(times),
                errors=len(data) - len(times),
                throughput_per_s=round(len(times) / elapsed, 2),
                median_ms=statistics.median(times) if times else None,
                p95_ms=times[math.ceil(0.95 * len(times)) - 1] if times else None,
            ),
            indent=2,
        )
    )
    if len(times) != len(data):
        raise SystemExit(1)
