# Deployment guide

## Single host

Use the [quick start](../README.md#quick-start) on a Docker host. Only port 3000 is bound to loopback. The database uses a named volume. Use `docker compose down` to stop while retaining data. Keep the original database password in the host secret store. Changing it in the environment alone will not rotate a password on an existing PostgreSQL volume.

For an internal deployment, put a TLS reverse proxy in front of the web service, restrict network access, limit request sizes and rates, and set request timeouts. Keep PostgreSQL and Redis private. Never expose the dashboard to residents with shared staff tokens.

For build networks using a private certificate authority, pass the trusted PEM bundle at build time. The mount is ephemeral.

```sh
docker build --secret id=ca_bundle,src="$SSL_CERT_FILE" -t civic-relay:local .
docker compose up -d --no-build
```

## Render with managed PostgreSQL and Redis

1. Create a dedicated PostgreSQL database on Neon or Supabase and a Redis-compatible service with native TCP, password authentication and blocking list operations. Use direct PostgreSQL connections with TLS. For Supabase select a private schema outside exposed API schemas and restrict access. The bootstrap role needs permission to create tables and indexes.
2. Connect the repository to a Render Docker web service using the root Dockerfile. Keep its default command. It binds to the injected PORT. Use `/health` to check database connectivity.
3. Create a background worker from the same commit. Set the Docker command to `python worker.py`. Start with one replica. Both services bootstrap the schema under a transaction lock.
4. Set the environment variables below in service settings. Generate independent staff tokens with `openssl rand -hex 32`. Do not upload a local environment file. Use the provider's TLS connection strings.
5. Check the web health endpoint, then sign in and submit a labelled sample. Confirm the state changes from Queued and an audit event appears. A healthy web service alone cannot prove the worker is running.
6. Review current [Render free tier limits](https://render.com/docs/free) and [worker pricing](https://render.com/docs/background-workers) before provisioning. Budget for an always-on worker. Free web services may sleep and free databases may have quotas. The local Compose setup needs no paid service.

| Variable | Web | Worker | Purpose |
|---|---|---|---|
| DATABASE_URL | yes | yes | PostgreSQL URI with credentials |
| REDIS_URL | yes | yes | Redis URI, preferably rediss over TLS |
| REPORTER_TOKEN | yes | no | Intake and status |
| REVIEWER_TOKEN | yes | no | Decisions and history |
| AUDITOR_TOKEN | yes | no | Read-only inspection |
| PORT | optional | no | Defaults to 3000 |

Compose builds the two URLs from DB_PASSWORD and CACHE_PASSWORD. BASE_URL overrides the local endpoint for the demo and load scripts. Only use trusted hosts as these clients send an access token.

## Verify and recover

- Watch `docker compose logs -f web worker`. Application events contain case IDs and error classes. Keep complaint text, coordinates and credentials out of infrastructure logs.
- PostgreSQL connections time out after 5 seconds, statements after 5 seconds and lock waits after 2 seconds. Redis uses a 2-second connection timeout and 3-second socket timeout. The worker wakes every second when idle. During dependency errors it waits 2 seconds before polling again.
- The local classifier operates on bounded input. Processing failures retry after 2 and 4 seconds, then become Failed. Database errors roll back the claim. Check the oldest queued case and Failed counts in addition to health.
- Back up PostgreSQL before releases, test restoration separately, and retain the previous image for rollback. Schema creation only handles initial setup. Plan migrations separately for future changes.
- CI uses disposable Compose services. Integration tests isolate records in a random PostgreSQL schema and mock provider calls. Pure model tests run the local functions offline.

## API references

[FastAPI security](https://fastapi.tiangolo.com/reference/security/) · [Psycopg connection contexts](https://www.psycopg.org/psycopg3/docs/basic/usage.html) · [Redis connection options](https://redis.readthedocs.io/en/stable/connections.html) · [PostgreSQL row locking](https://www.postgresql.org/docs/current/sql-select.html)

## Render free demo

The root [Blueprint](../render.yaml) uses a single Docker web instance in Singapore. The supervisor runs both the API and worker and exits if either process fails. Free web instances sleep after 15 idle minutes. Jobs resume on wake. Render Postgres expires after 30 days on the free plan. Export any required data before expiry. PostgreSQL uses the private network. Redis runs inside the web container on loopback, with a 16 MB limit and no disk persistence. It holds only wake signals.

With SEED_DEMO enabled, the first launch on an empty database submits twelve synthetic reports through the authenticated API and logs their processing status. Sign in with the appropriate generated token from the web service’s Environment tab in Render. Keep tokens private. Use synthetic data only.

## Priority and resolution timers

The dashboard starts with active High reports, then unclassified reports, then Routine reports, oldest first within each group. Closed reports appear last. Select Newest first for the original order.

The demo resolution targets are 60 minutes for High and 1,440 minutes for Routine. Set SLA_HIGH_MINUTES and SLA_ROUTINE_MINUTES to positive whole minutes on the web service to match your policy. Time runs continuously from submission, including time spent waiting for classification. Changing urgency recalculates the target from the original submission. Closed and duplicate reports have no active countdown. These timers do not send notifications.

## Staff identity

For the seeded demo only, use demo-reviewer, demo-reporter or demo-auditor and the corresponding generated environment token. Outside the demo, set STAFF_ACCOUNTS to a JSON object keyed by unique lowercase staff usernames. Each entry contains a role (reporter, reviewer or auditor) and a unique key generated with `openssl rand -hex 32`. Store the entire JSON value in the host secret manager. Never reuse usernames. Disable SEED_DEMO before configuring named accounts. Demo bearer tokens and script access are disabled when STAFF_ACCOUNTS is set.

Sign in with the username and personal key. The API issues an eight-hour session, stores only its digest, and invalidates it on logout. Remove or rotate a key and restart all web instances to revoke that staff member’s access. Events record the actor and role, with before and after values for decisions. The database blocks routine audit edits and deletions. Login and logout events have no case ID. Database owners still control the database. Set rate limits at the TLS proxy.

Opening Map view loads OpenStreetMap street tiles for the current page’s area. This discloses approximate map bounds to the tile provider. Location access is optional and coordinates are editable before submission.

## Receipt and attachment handling

Give the submitter the tracking code shown after intake. Treat it as a private bearer credential. The unauthenticated tracking form sends the code in the POST body and shows only category and status. Apply request rate limits and disable body logging at the proxy.

Staff may attach one JPEG or PNG per report. The server checks the content and declared media type, rejects animated or oversized images (5 MiB, 12 megapixels, 10,000 pixels per side), and re-encodes as JPEG up to 1,600 pixels per side without original metadata. The database stores the processed photo. Its size counts against your database quota. Upload is separate from report creation, so retry a failed upload from the case instead of resubmitting. Do not upload sensitive photos to the demo.
