import hashlib
import os
import secrets
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, TypeAdapter

from store import audit, db

router = APIRouter()
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.-]{1,47}$")]


class Account(BaseModel):
    role: Literal["reporter", "reviewer", "auditor"]
    key: str = Field(min_length=32, max_length=256, pattern=r"^[!-~]+$")


class Login(BaseModel):
    username: Name
    key: str = Field(max_length=256)


def accounts():
    config = os.getenv("STAFF_ACCOUNTS")
    if config:
        people = TypeAdapter(dict[Name, Account]).validate_json(config)
    else:
        people = {
            "demo-" + role: Account(role=role, key=os.environ[role.upper() + "_TOKEN"])
            for role in ("reporter", "reviewer", "auditor")
        }
    if (
        not people
        or "worker" in people
        or len({u.key for u in people.values()}) != len(people)
    ):
        raise RuntimeError(
            "Provide unique personal keys and reserve worker for automation"
        )
    return people


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class Staff:
    name: str
    role: str
    session: str


@router.post("/login")
def login(form: Login):
    person = accounts().get(form.username)
    if not person or not secrets.compare_digest(person.key.encode(), form.key.encode()):
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(32)
    with db() as c:
        c.execute("DELETE FROM staff_sessions WHERE expires <= now()")
        c.execute(
            "INSERT INTO staff_sessions(digest,username,fingerprint) VALUES (%s,%s,%s)",
            (digest(token), form.username, digest(person.role + person.key)),
        )
        audit(c, None, form.username, "Login", role=person.role)
    return {"token": token}


def auth(credentials: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    people = accounts()
    key = credentials.credentials
    # Local scripts retain demo access only until named accounts are configured.
    if not os.getenv("STAFF_ACCOUNTS"):
        for name, person in people.items():
            if secrets.compare_digest(key.encode(), person.key.encode()):
                return Staff(name, person.role, "")
    with db() as c:
        session = c.execute(
            "SELECT username,fingerprint FROM staff_sessions WHERE digest=%s AND expires>now()",
            (digest(key),),
        ).fetchone()
    if session:
        person = people.get(session["username"])
        if person and session["fingerprint"] == digest(person.role + person.key):
            return Staff(session["username"], person.role, digest(key))
    raise HTTPException(401, "Session expired")


User = Annotated[Staff, Depends(auth)]


@router.post("/logout")
def logout(user: User):
    with db() as c:
        c.execute("DELETE FROM staff_sessions WHERE digest=%s", (user.session,))
        audit(c, None, user.name, "Logout", role=user.role)
    return {"signed_out": True}
