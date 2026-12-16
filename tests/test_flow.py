import os
import uuid
from unittest.mock import Mock

import pytest
import redis
from fastapi.testclient import TestClient

from api import app
from store import cache, db
from worker import process

item = dict(text="Broken streetlight", lang="en", lat=18.5, lon=73.9, sample=True)
decision = dict(category="Power", urgency="High", status="Assigned")


def headers(role="reviewer"):
    return {"Authorization": "Bearer " + os.environ[role.upper() + "_TOKEN"]}


@pytest.fixture
def client(monkeypatch):
    schema = "test_" + uuid.uuid4().hex
    with db() as c:
        c.execute(f"CREATE SCHEMA {schema}")
    try:
        monkeypatch.setenv("PGOPTIONS", "-c search_path=" + schema)
        with TestClient(app) as test:
            yield test
    finally:
        with db() as c:
            c.execute(f"DROP SCHEMA {schema} CASCADE")


def fake(confidence=0.3):
    return Mock(
        return_value=dict(
            embedding=[1.0, 0.0],
            confidence=confidence,
            category="Power",
            urgency="Routine",
        )
    )


def test_permissions(client):
    assert client.get("/cases").status_code == 401
    assert (
        client.post("/cases", headers=headers("auditor"), json=item).status_code == 403
    )
    for bad in [
        dict(lat=91),
        dict(lang="fr"),
        dict(text="     "),
        dict(status="Resolved"),
    ]:
        assert (
            client.post("/cases", headers=headers(), json=item | bad).status_code == 422
        )
    assert (
        client.patch("/cases/1", headers=headers("reporter"), json=decision).status_code
        == 403
    )
    assert client.get("/cases/1", headers=headers()).status_code == 404


def test_review(client):
    assert cache.ping()
    assert (
        client.post("/cases", headers=headers("reporter"), json=item).status_code == 202
    )
    assert process(fake())
    path = "/cases/1"
    assert client.get(path, headers=headers()).json()["status"] == "Review"
    assert "events" not in client.get(path, headers=headers("reporter")).json()
    assert (
        client.patch(
            path, headers=headers(), json=decision | dict(status="Duplicate")
        ).status_code
        == 409
    )
    for status in ["Assigned", "Resolved"]:
        assert (
            client.patch(
                path, headers=headers(), json=decision | dict(status=status)
            ).status_code
            == 200
        )
    assert [
        e["action"]
        for e in client.get(path, headers=headers("auditor")).json()["events"]
    ] == ["Queued", "Review", "Assigned", "Resolved"]


def test_duplicates(client):
    for change in [{}, {}, dict(sample=False), dict(lat=19)]:
        client.post("/cases", headers=headers(), json=item | change).raise_for_status()
        assert process(fake(0.9))
    rows = client.get("/cases", headers=headers()).json()["items"]
    assert [x["candidate"] for x in rows] == [None, None, 1, None]
    assert (
        client.patch(
            "/cases/2", headers=headers(), json=decision | dict(status="Duplicate")
        ).status_code
        == 200
    )


def test_outage(client, monkeypatch):
    monkeypatch.setattr(cache, "lpush", Mock(side_effect=redis.ConnectionError()))
    assert client.post("/cases", headers=headers(), json=item).status_code == 202
    provider = Mock(side_effect=TimeoutError)
    for _ in range(3):
        with db() as c:
            c.execute("UPDATE cases SET available=now()")
        assert process(provider)
    assert not process(provider)
    assert provider.call_count == 3
    assert client.get("/cases/1", headers=headers()).json()["status"] == "Failed"
    assert client.patch("/cases/1", headers=headers(), json=decision).status_code == 200


@pytest.mark.parametrize("new_match", [False, True])
def test_candidate_window(client, new_match):
    with db() as c:
        c.execute(
            """
            INSERT INTO cases(text,lang,lat,lon,sample,status,embedding)
            SELECT 'previous','en',18.5,
                CASE WHEN n=%s THEN 73.9 ELSE %s END,true,'Assigned',
                CASE WHEN n=%s THEN ARRAY[1.,0.] ELSE ARRAY[0.,1.] END
            FROM generate_series(1,501) n
        """,
            (
                501 if new_match else 1,
                73.9 if new_match else 5,
                501 if new_match else 1,
            ),
        )
    i = client.post("/cases", headers=headers(), json=item).json()["id"]
    assert process(fake(0.9))
    candidate = client.get(f"/cases/{i}", headers=headers()).json()["candidate"]
    assert candidate == (501 if new_match else 1)


def test_database_error_does_not_block_queue(client):
    for _ in range(2):
        client.post("/cases", headers=headers(), json=item).raise_for_status()
    with db() as c:
        c.execute("ALTER TABLE cases ADD CHECK (id <> 1 OR category IS NULL)")
    for attempt in range(1, 4):
        assert process(fake(0.9))
        with db() as c:
            row = c.execute("SELECT * FROM cases WHERE id=1").fetchone()
            assert row["attempts"] == attempt
            assert row["status"] == ("Failed" if attempt == 3 else "Queued")
        if attempt == 1:
            assert process(fake(0.9))
            assert (
                client.get("/cases/2", headers=headers()).json()["status"] == "Assigned"
            )
        with db() as c:
            c.execute("UPDATE cases SET available=now() WHERE id=1")
    assert not process(fake())
    assert (
        client.get("/cases/1", headers=headers()).json()["events"][-1]["details"][
            "error"
        ]
        == "CheckViolation"
    )


def test_idempotency(client):
    from concurrent.futures import ThreadPoolExecutor

    h = headers() | {"Idempotency-Key": "request-123"}
    with ThreadPoolExecutor(2) as pool:
        responses = list(
            pool.map(lambda _: client.post("/cases", headers=h, json=item), range(2))
        )
    assert [r.status_code for r in responses] == [202, 202]
    assert responses[0].json() == responses[1].json()
    assert len(client.get("/cases", headers=h).json()["items"]) == 1
    i = responses[0].json()["id"]
    assert len(client.get(f"/cases/{i}", headers=h).json()["events"]) == 1
    assert client.post("/cases", headers=h, json=item | {"lat": 1}).status_code == 409
    assert (
        client.post(
            "/cases", headers=h | {"Idempotency-Key": ""}, json=item
        ).status_code
        == 422
    )


def test_global_filters(client):
    with db() as c:
        c.execute("""
            INSERT INTO cases(text,lang,lat,lon,sample,status,urgency)
            SELECT CASE WHEN n=1 THEN 'Drain 100%' ELSE 'Other report' END,
                CASE WHEN n=1 THEN 'mr' ELSE 'hi' END, 18,73,true,
                CASE WHEN n=1 THEN 'Review' ELSE 'Resolved' END,
                CASE WHEN n=1 THEN 'High' ELSE 'Routine' END
            FROM generate_series(1,101) n
        """)

    def listing(**params):
        return client.get("/cases", headers=headers(), params=params).json()

    assert [
        x["id"] for x in listing(q="drain", lang="mr", status="Review")["items"]
    ] == [1]
    assert listing(q="%")["counts"]["total"] == 1
    assert listing(q="#1")["counts"]["total"] == 1
    assert listing(lang="hi", status="Review")["items"] == []
    assert listing()["counts"] == {
        "total": 101,
        "review": 1,
        "high": 1,
        "resolved": 100,
    }
    assert listing()["has_more"]
    assert not listing(lang="hi")["has_more"]
    assert listing(before=2)["counts"]["total"] == 101
    assert listing(before=2)["items"][0]["id"] == 1


def test_priority_queue(client, monkeypatch):
    monkeypatch.setenv("SLA_HIGH_MINUTES", "30")
    monkeypatch.setenv("SLA_ROUTINE_MINUTES", "120")
    with db() as c:
        c.execute("""
            INSERT INTO cases(text,lang,lat,lon,sample,status,urgency,created)
            SELECT 'report','en',18,73,true,
              CASE WHEN n=3 THEN 'Resolved' ELSE 'Review' END,
              CASE WHEN n<=3 THEN 'High' ELSE 'Routine' END,
              now()-n*interval '20 minutes'
            FROM generate_series(1,102) n
        """)

    def page(offset):
        return client.get(
            "/cases", headers=headers(), params={"sort": "priority", "offset": offset}
        ).json()["items"]

    first, second = page(0), page(100)
    assert [r["id"] for r in first[:3]] == [2, 1, 102]
    assert len({r["id"] for r in first + second}) == 102
    assert second[-1]["id"] == 3 and second[-1]["sla_remaining_seconds"] is None
    assert first[0]["age_seconds"] >= 2400
    assert first[0]["sla_remaining_seconds"] == 1800 - first[0]["age_seconds"]
    assert first[2]["sla_remaining_seconds"] == 7200 - first[2]["age_seconds"]


def test_individual_sessions(client, monkeypatch):
    import json
    import secrets

    alice, bob = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    monkeypatch.setenv(
        "STAFF_ACCOUNTS",
        json.dumps(
            {
                "alice": {"role": "reviewer", "key": alice},
                "bob": {"role": "reviewer", "key": bob},
            }
        ),
    )

    def login(user, key):
        return client.post("/login", json={"username": user, "key": key})

    assert login("bob", alice).status_code == 401

    def session(user, key):
        return {"Authorization": "Bearer " + login(user, key).json()["token"]}

    a, b = session("alice", alice), session("bob", bob)
    assert client.get("/cases", headers=headers()).status_code == 401
    client.post("/cases", headers=a, json=item).raise_for_status()
    assert process(fake())
    client.patch("/cases/1", headers=b, json=decision).raise_for_status()
    history = client.get("/cases/1", headers=a).json()["events"]
    assert [e["actor"] for e in history] == ["alice", "worker", "bob"]
    assert history[-1]["details"]["before"]["urgency"] == "Routine"
    client.post("/logout", headers=a).raise_for_status()
    assert client.get("/cases", headers=a).status_code == 401
    with db() as c:
        c.execute("UPDATE staff_sessions SET expires=now()-interval '1 second'")
    assert client.get("/cases", headers=b).status_code == 401


def test_citizen_tracking(client):
    h = headers() | {"Idempotency-Key": "citizen-test"}
    result = client.post("/cases", headers=h, json=item).json()
    key = result["tracking_id"]
    assert uuid.UUID(key).version == 4
    assert client.post("/cases", headers=h, json=item).json()["tracking_id"] == key
    assert (
        client.post("/track", json={"tracking_id": str(uuid.uuid4())}).status_code
        == 404
    )
    assert process(fake(0.9))
    info = client.post("/track", json={"tracking_id": key}).json()
    assert info == {"status": "Assigned", "category": "Power"}
    assert "tracking_id" not in client.get("/cases", headers=h).json()["items"][0]


def test_photo(client):
    from io import BytesIO
    from PIL import Image

    client.post("/cases", headers=headers(), json=item).raise_for_status()
    path = "/cases/1/photo"
    stream = BytesIO()
    Image.new("RGB", (8, 8)).save(stream, "PNG")
    data = stream.getvalue()

    def upload(body, mime="image/png", role="reviewer"):
        return client.put(
            path, headers=headers(role) | {"Content-Type": mime}, content=body
        ).status_code

    assert upload(b"bad") == 415
    assert upload(data, "image/jpeg") == 415
    assert upload(data, "text/html") == 415
    assert upload(b"x" * (5 * 1024 * 1024 + 1)) == 413
    assert upload(data, role="auditor") == 403
    assert upload(data) == 201
    assert upload(data) == 409
    assert client.get(path).status_code == 401
    photo = client.get(path, headers=headers())
    assert Image.open(BytesIO(photo.content)).format == "JPEG"
    assert photo.headers["Cache-Control"] == "no-store"
    assert (
        client.get("/cases/1", headers=headers()).json()["events"][-1]["action"]
        == "Photo added"
    )
