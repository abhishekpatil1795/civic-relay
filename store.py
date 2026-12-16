from pathlib import Path
import json
import os

import psycopg
import redis
from psycopg.rows import dict_row
from redis.backoff import NoBackoff
from redis.retry import Retry

cache = redis.Redis.from_url(
    os.environ["REDIS_URL"],
    socket_timeout=3,
    socket_connect_timeout=2,
    retry=Retry(NoBackoff(), 0),
)


def log(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)


def db():
    conn = psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5
    )
    conn.execute("SET LOCAL statement_timeout='5s'")
    conn.execute("SET LOCAL lock_timeout='2s'")
    return conn


def init():
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtext(current_schema()),7291)")
        c.execute("""CREATE TABLE IF NOT EXISTS cases(
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  text text NOT NULL, lang text NOT NULL, lat float8 NOT NULL, lon float8 NOT NULL,
  sample boolean NOT NULL, created timestamptz DEFAULT now(), status text DEFAULT 'Queued',
  category text, urgency text, confidence float8, embedding float8[], candidate bigint REFERENCES cases,
  attempts int DEFAULT 0, available timestamptz DEFAULT now(), processed timestamptz);
  CREATE INDEX IF NOT EXISTS pending ON cases(available,id) WHERE status='Queued';
  CREATE INDEX IF NOT EXISTS nearby ON cases(sample,lat,created);
  CREATE TABLE IF NOT EXISTS events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  case_id bigint REFERENCES cases, actor text, action text, details jsonb, at timestamptz DEFAULT clock_timestamp())""")
        for migration in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            c.execute(migration.read_text())


def audit(c, i, actor, action, **details):
    c.execute(
        "INSERT INTO events(case_id,actor,action,details) VALUES (%s,%s,%s,%s)",
        (i, actor, action, json.dumps(details)),
    )
