import asyncio
from io import BytesIO
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageOps
from pydantic import BaseModel

from staff import User
from store import audit, db

router = APIRouter()
LIMIT = 5 * 1024 * 1024
FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG"}
processing = asyncio.Semaphore(1)


class Receipt(BaseModel):
    tracking_id: UUID


@router.post("/track")
def track(receipt: Receipt, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with db() as c:
        row = c.execute(
            "SELECT status,category FROM cases WHERE tracking_id=%s",
            (receipt.tracking_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Unknown tracking code")
    return row


def store_photo(i, data, mime, user):
    try:
        with Image.open(BytesIO(data), formats=[FORMATS[mime]]) as image:
            if (
                image.width * image.height > 12000000
                or image.width > 10000
                or image.height > 10000
            ):
                raise HTTPException(413, "Image dimensions too large")
            if getattr(image, "is_animated", False):
                raise HTTPException(415, "Use a still image")
            image.thumbnail((1600, 1600))
            clean = ImageOps.exif_transpose(image).convert("RGB")
            clean.info.clear()
            output = BytesIO()
            clean.save(output, "JPEG", quality=85)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(415, "Invalid photo")
    with db() as c:
        if not c.execute("SELECT id FROM cases WHERE id=%s", (i,)).fetchone():
            raise HTTPException(404)
        if not c.execute(
            "INSERT INTO case_photos VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING case_id",
            (i, output.getvalue()),
        ).fetchone():
            raise HTTPException(409, "Photo already attached")
        audit(c, i, user.name, "Photo added", role=user.role)
    return {"attached": True}


@router.put("/cases/{i}/photo", status_code=201)
async def upload(i: int, request: Request, user: User):
    if user.role == "auditor":
        raise HTTPException(403)
    mime = request.headers.get("content-type")
    if mime not in FORMATS:
        raise HTTPException(415)
    if int(request.headers.get("content-length", "0")) > LIMIT:
        raise HTTPException(413)
    data = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(data) + len(chunk) > LIMIT:
                    raise HTTPException(413)
                data.extend(chunk)
            async with processing:
                return await run_in_threadpool(store_photo, i, data, mime, user)
    except TimeoutError:
        raise HTTPException(408)


@router.get("/cases/{i}/photo")
def photo(i: int, user: User):
    with db() as c:
        row = c.execute(
            "SELECT content FROM case_photos WHERE case_id=%s", (i,)
        ).fetchone()
    if not row:
        raise HTTPException(404)
    return Response(
        content=row["content"],
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
