import os
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
import redis
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from attachments import router as attachments
from staff import User, router, accounts
from pydantic import BaseModel, ConfigDict, Field

from store import audit, cache, db, init, log


@asynccontextmanager
async def lifespan(app):
    accounts()
    init()
    yield


app = FastAPI(title="Civic Relay", lifespan=lifespan)
app.include_router(router)
app.include_router(attachments)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.exception_handler(psycopg.Error)
async def unavailable(request, exc):
    log("database_error", kind=type(exc).__name__)
    return JSONResponse({"detail": "Database unavailable"}, 503)


class Complaint(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )
    text: str = Field(min_length=4, max_length=1500, pattern=r"^[^\x00]+$")
    lang: Literal["en", "hi", "mr"]
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    sample: bool = False


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Literal["Water", "Power", "Roads", "Waste", "Other"]
    urgency: Literal["High", "Routine"]
    status: Literal["Assigned", "Resolved", "Duplicate"]


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/health")
def health():
    with db() as c:
        c.execute("SELECT 1")
    return {"database": "ready"}


@app.post("/cases", status_code=202)
def submit(
    item: Complaint,
    user: User,
    idempotency_key: Annotated[
        str | None, Header(pattern=r"^[A-Za-z0-9._:-]{1,128}$")
    ] = None,
):
    if user.role == "auditor":
        raise HTTPException(403)
    with db() as c:
        key = f"{user.name}:{idempotency_key}" if idempotency_key else None
        row = c.execute(
            """INSERT INTO cases(text,lang,lat,lon,sample,idempotency_key)
               VALUES (%(text)s,%(lang)s,%(lat)s,%(lon)s,%(sample)s,%(key)s)
               ON CONFLICT (idempotency_key) DO NOTHING RETURNING id,tracking_id""",
            item.model_dump() | {"key": key},
        ).fetchone()
        if not row:
            prior = c.execute(
                "SELECT id,tracking_id,text,lang,lat,lon,sample FROM cases WHERE idempotency_key=%s",
                (key,),
            ).fetchone()
            i = prior.pop("id")
            tracking_id = prior.pop("tracking_id")
            if prior != item.model_dump():
                raise HTTPException(409, "Key already used for another complaint")
            return {"id": i, "status": "Queued", "tracking_id": tracking_id}
        i = row["id"]
        audit(c, i, user.name, "Queued", role=user.role, sample=item.sample)
    try:
        cache.lpush("relay:wake", "1")
        cache.ltrim("relay:wake", 0, 99)
    except redis.RedisError:
        log("wake_failed", case=i)
    log("accepted", case=i)
    return dict(id=i, status="Queued", tracking_id=row["tracking_id"])


fields = "id,text,lang,lat,lon,sample,status,created,category,urgency,confidence,candidate,processed"


@app.get("/cases")
def cases(
    user: User,
    sort: Literal["newest", "priority"] = "newest",
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    before: Annotated[int, Query(gt=0, le=9223372036854775807)] = 9223372036854775807,
    q: Annotated[str, Query(max_length=1500, pattern=r"^[^\x00]*$")] = "",
    lang: Literal["en", "hi", "mr"] | None = None,
    status: Literal["Queued", "Review", "Assigned", "Resolved", "Duplicate", "Failed"]
    | None = None,
):
    order = "id DESC"
    if sort == "priority":
        order = """CASE WHEN status IN ('Resolved','Duplicate') THEN 3
                     WHEN urgency='High' THEN 0 WHEN urgency IS NULL THEN 1 ELSE 2 END,
                     created, id"""
    filters = []
    params = {"before": before, "lang": lang, "status": status, "q": q.strip()}
    params["offset"] = offset
    if lang:
        filters.append("lang=%(lang)s")
    if status:
        filters.append("status=%(status)s")
    if params["q"].startswith("#") and params["q"][1:].isdigit():
        filters.append("id::text = substring(%(q)s from 2)")
    elif params["q"]:
        filters.append("strpos(lower(text),lower(%(q)s))>0 OR strpos(id::text,%(q)s)>0")
    where = " AND ".join(f"({term})" for term in filters) or "true"
    with db() as c:
        # Count the whole filtered set, applying the cursor only to the page.
        result = c.execute(
            f"""
            WITH filtered AS NOT MATERIALIZED (SELECT {fields} FROM cases WHERE {where}),
            page AS (SELECT *, greatest(0, floor(extract(epoch FROM now()-created)))::bigint AS age_seconds
                     FROM filtered WHERE id<%(before)s ORDER BY {order} LIMIT 101 OFFSET %(offset)s)
            SELECT count(*) AS total,
                count(*) FILTER (WHERE status='Review') AS review,
                count(*) FILTER (WHERE urgency='High') AS high,
                count(*) FILTER (WHERE status='Resolved') AS resolved,
                (SELECT json_agg(page ORDER BY {order}) FROM page) AS items
            FROM filtered
        """,
            params,
        ).fetchone()
        rows = result.pop("items") or []
        minutes = {
            "High": int(os.getenv("SLA_HIGH_MINUTES", "60")),
            "Routine": int(os.getenv("SLA_ROUTINE_MINUTES", "1440")),
        }
        for row in rows:
            target = minutes.get(row["urgency"])
            row["sla_remaining_seconds"] = (
                target * 60 - row["age_seconds"]
                if target and row["status"] not in ("Resolved", "Duplicate")
                else None
            )
        return dict(
            role=user.role,
            username=user.name,
            items=rows[:100],
            counts=result,
            has_more=len(rows) > 100,
        )


@app.get("/cases/{i}")
def detail(i: int, user: User):
    with db() as c:
        row = c.execute(
            f"SELECT {fields}, EXISTS(SELECT 1 FROM case_photos WHERE case_id=cases.id) AS has_photo FROM cases WHERE id=%s",
            (i,),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        if user.role != "reporter":
            row["events"] = c.execute(
                "SELECT actor,action,details,at FROM events WHERE case_id=%s ORDER BY id",
                (i,),
            ).fetchall()
        return row


@app.patch("/cases/{i}")
def decide(i: int, item: Decision, user: User):
    if user.role != "reviewer":
        raise HTTPException(403)
    with db() as c:
        row = c.execute(
            "SELECT status,candidate,category,urgency FROM cases WHERE id=%s FOR UPDATE",
            (i,),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        allowed = {
            "Review": ["Assigned", "Duplicate"],
            "Failed": ["Assigned"],
            "Assigned": ["Resolved"],
        }
        if item.status not in allowed.get(row["status"], []) or (
            item.status == "Duplicate" and not row["candidate"]
        ):
            raise HTTPException(409, "Invalid transition")
        c.execute(
            "UPDATE cases SET category=%s,urgency=%s,status=%s,candidate=CASE WHEN %s THEN candidate END WHERE id=%s",
            (item.category, item.urgency, item.status, item.status == "Duplicate", i),
        )
        audit(
            c,
            i,
            user.name,
            item.status,
            role=user.role,
            before=row,
            category=item.category,
            urgency=item.urgency,
            candidate=row["candidate"],
        )
    return {"status": item.status}
