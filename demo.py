"""Place 12 labelled sample complaints into the live queue."""

import os
import time

import httpx

from benchmark import samples


def client():
    return httpx.Client(
        base_url=os.getenv("BASE_URL", "http://127.0.0.1:3000"),
        headers={"Authorization": "Bearer " + os.environ["REPORTER_TOKEN"]},
        timeout=8,
    )


def submit(c, item):
    start = time.perf_counter()
    i = c.post("/cases", json=item).raise_for_status().json()["id"]
    for _ in range(100):
        row = c.get(f"/cases/{i}").raise_for_status().json()
        if row["status"] != "Queued":
            if row["status"] == "Failed":
                raise RuntimeError("Job failed")
            return row, round(1000 * (time.perf_counter() - start), 1)
        time.sleep(0.1)
    raise TimeoutError(i)


if __name__ == "__main__":
    data = list(samples())
    with client() as c:
        for index in [0, 4, 8, 12, 17, 20, 24, 32, 11, 1, 22, 18]:
            row, ms = submit(c, data[index][0])
            print(
                row["id"],
                row["lang"],
                row["category"],
                row["urgency"],
                row["status"],
                ms,
                "ms",
            )
