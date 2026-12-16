"""Supervise the API and queue consumer within a single free web instance."""

import os
import signal
import subprocess
import sys
from threading import Event, Thread

import httpx

from store import db, log


def seed_demo(stop):
    """Exercise authenticated intake on the first boot of an empty demo."""
    from demo import samples, submit

    with httpx.Client(
        base_url="http://127.0.0.1:" + os.getenv("PORT", "3000"),
        headers={"Authorization": "Bearer " + os.environ["REPORTER_TOKEN"]},
        trust_env=False,
        timeout=8,
    ) as client:
        for _ in range(30):
            if stop.wait(1):
                return
            try:
                if client.get("/health").is_success:
                    break
            except httpx.TransportError:
                continue
        else:
            log("demo_start_timeout")
            return
        with db() as conn:
            if conn.execute("SELECT 1 FROM cases LIMIT 1").fetchone():
                return
        data = list(samples())
        for index in [0, 4, 8, 12, 17, 20, 24, 32, 11, 1, 22, 18]:
            if stop.is_set():
                return
            row, elapsed = submit(client, data[index][0])
            log(
                "demo_verified",
                case=row["id"],
                status=row["status"],
                elapsed_ms=elapsed,
            )


def main():
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    children = {}
    try:
        if os.environ["REDIS_URL"] == "redis://127.0.0.1:6379/0":
            children["redis"] = subprocess.Popen(
                [
                    "redis-server",
                    "--bind",
                    "127.0.0.1",
                    "--dir",
                    "/tmp",
                    "--save",
                    "",
                    "--appendonly",
                    "no",
                    "--maxmemory",
                    "16mb",
                ]
            )
        children["worker"] = subprocess.Popen([sys.executable, "worker.py"])
        children["api"] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "api:app",
                "--host",
                "0.0.0.0",
                "--port",
                os.getenv("PORT", "3000"),
                "--no-access-log",
            ]
        )
        if os.getenv("SEED_DEMO") == "true":
            Thread(target=seed_demo, args=(stop,), daemon=True).start()
        while not stop.wait(1):
            for name, child in children.items():
                if child.poll() is not None:
                    log("unexpected_exit", process=name, code=child.returncode)
                    return 1
        return 0
    finally:
        for child in children.values():
            child.terminate()
        for child in children.values():
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
