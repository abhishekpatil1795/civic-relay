import os
import time
from math import cos, radians

import psycopg
import redis

from model import classify, match
from store import audit, cache, db, init, log


def process(provider=classify):
    with db() as c:
        # Serialize selection and matching so simultaneous reports see each other.
        if not c.execute(
            "SELECT pg_try_advisory_xact_lock(hashtext(current_schema()),7292) AS ok"
        ).fetchone()["ok"]:
            return False
        row = c.execute(
            "SELECT * FROM cases WHERE status='Queued' AND available<=now() ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if not row:
            return False
        i = row["id"]
        c.execute("SAVEPOINT triage")
        try:
            prediction = provider(row["text"])
            # Longitude degrees narrow near the poles. Include wrapped distances.
            span = min(180, 0.0014 / max(1e-9, cos(radians(abs(row["lat"]) + 0.0014))))
            nearby = c.execute(
                """SELECT id,lat,lon,embedding FROM cases WHERE sample=%s AND lat BETWEEN %s AND %s
    AND least(abs(lon-%s),360-abs(lon-%s)) <= %s
    AND created>now()-interval '7 days' AND embedding IS NOT NULL AND status NOT IN ('Duplicate','Resolved')
    ORDER BY created DESC, id DESC LIMIT 500""",
                (
                    row["sample"],
                    row["lat"] - 0.0014,
                    row["lat"] + 0.0014,
                    row["lon"],
                    row["lon"],
                    span,
                ),
            ).fetchall()
            score, other = max(
                ((match(row | prediction, b), b["id"]) for b in nearby),
                default=(0, None),
            )
            candidate = other if score >= 0.85 else None
            status = (
                "Review"
                if prediction["confidence"] < 0.55
                or candidate
                or prediction["urgency"] == "High"
                else "Assigned"
            )
            c.execute(
                """UPDATE cases SET category=%(category)s,urgency=%(urgency)s,confidence=%(confidence)s,
    embedding=%(embedding)s,candidate=%(candidate)s,status=%(status)s,processed=clock_timestamp() WHERE id=%(id)s""",
                prediction | dict(candidate=candidate, id=i, status=status),
            )
            audit(
                c,
                i,
                "worker",
                status,
                category=prediction["category"],
                urgency=prediction["urgency"],
                candidate=candidate,
                confidence=prediction["confidence"],
                similarity=round(score, 3),
            )
        except Exception as exc:
            # Clear the failed statement while retaining the claim and row lock.
            c.execute("ROLLBACK TO SAVEPOINT triage")
            attempt = row["attempts"] + 1
            status = "Failed" if attempt >= 3 else "Queued"
            c.execute(
                "UPDATE cases SET attempts=%s,status=%s,available=now()+%s*interval '1 second' WHERE id=%s",
                (attempt, status, 2**attempt, i),
            )
            audit(c, i, "worker", status, attempt=attempt, error=type(exc).__name__)
    log("processed", case=i, status=status)
    return True


def run():
    provider = classify
    if os.getenv("CATEGORY_MODEL") == "minilm":
        from semantic import classify as provider, encoder
        encoder()
    init()
    while True:
        try:
            if not process(provider):
                cache.blpop("relay:wake", timeout=1)
        except (redis.RedisError, psycopg.Error) as e:
            log("dependency_error", kind=type(e).__name__)
            time.sleep(2)


if __name__ == "__main__":
    run()
