"""HTTP API. Customers' channels can add enquiries. Only staff can see, approve or reject them."""
from __future__ import annotations

import hashlib
import hmac
import json
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .config import Settings, desk_names, load_desk
from .graph import answer
from .llm import LocalModel
from .store import Store


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = Settings()
    if len(s.staff_key) < 16 or len(s.channel_key) < 16 or s.staff_key == s.channel_key:
        raise RuntimeError("Set STAFF_KEY and CHANNEL_KEY to two different secrets of at least 16 characters")
    app.state.settings = s
    app.state.store = getattr(app.state, "store", None) or Store(s.database_url)
    app.state.model = getattr(app.state, "model", None) or LocalModel(s)
    app.state.desks = {n: load_desk(s.desks_dir, n) for n in desk_names(s.desks_dir)}
    for d in app.state.desks.values():
        app.state.store.load_documents(d, app.state.model)
    yield


app = FastAPI(title="Private Agent Desk", lifespan=lifespan)


def need_staff(request: Request, x_staff_key: Annotated[str, Header()] = "",
               x_staff_name: Annotated[str, Header(max_length=80)] = "") -> str:
    if not hmac.compare_digest(x_staff_key.encode(), request.app.state.settings.staff_key.encode()):
        raise HTTPException(401, "Staff key required")
    if not x_staff_name.strip():
        raise HTTPException(400, "Say who you are in X-Staff-Name")
    return x_staff_name.strip()


def need_channel(request: Request, x_channel_key: Annotated[str, Header()] = "") -> None:
    if not hmac.compare_digest(x_channel_key.encode(), request.app.state.settings.channel_key.encode()):
        raise HTTPException(401, "Channel key required")


class Enquiry(BaseModel):
    desk: str
    customer_id: str = Field(min_length=1, max_length=40)
    question: str = Field(min_length=3, max_length=2000)


class Decision(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=4000)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/enquiries", status_code=201, dependencies=[Depends(need_channel)])
def add(e: Enquiry, request: Request) -> dict:
    desk = request.app.state.desks.get(e.desk)
    if not desk:
        raise HTTPException(404, "No such desk")
    r = answer(desk, request.app.state.store, request.app.state.model, e.customer_id, e.question)
    return {"id": r["id"], "status": r["status"]}      # the customer's channel never sees an unapproved draft


@app.get("/enquiries")
def queue(request: Request, _: Annotated[str, Depends(need_staff)]) -> list[dict]:
    return request.app.state.store.queue()


@app.get("/enquiries/{eid}")
def one(eid: int, request: Request, _: Annotated[str, Depends(need_staff)]) -> dict:
    row = request.app.state.store.get(eid)
    if not row:
        raise HTTPException(404, "No such enquiry")
    return row


@app.post("/enquiries/{eid}/send")
def send(eid: int, d: Decision, request: Request, jobs: BackgroundTasks, who: Annotated[str, Depends(need_staff)]) -> dict:
    row = request.app.state.store.get(eid)
    if not row:
        raise HTTPException(404, "No such enquiry")
    text = d.text or row["draft"]
    if not text:
        raise HTTPException(400, "There is no draft, so write the reply yourself")
    done = request.app.state.store.decide(eid, "sent", text, who)
    if not done:
        raise HTTPException(409, "Someone has already dealt with this one")
    jobs.add_task(deliver, request.app.state.settings, done)
    return {"id": eid, "status": "sent"}


@app.post("/enquiries/{eid}/reject")
def reject(eid: int, request: Request, who: Annotated[str, Depends(need_staff)]) -> dict:
    if not request.app.state.store.decide(eid, "rejected", None, who):
        raise HTTPException(409, "Someone has already dealt with this one")
    return {"id": eid, "status": "rejected"}


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def deliver(s: Settings, row: dict) -> None:
    """Passes the approved reply to your email or WhatsApp system, signed so it can prove where it came from."""
    if not s.webhook_url:
        return
    body = json.dumps({"id": row["id"], "customer_id": row["customer_id"], "text": row["final"]}).encode()
    try:
        httpx.post(s.webhook_url, content=body, timeout=10, headers={
            "Content-Type": "application/json", "X-Signature": sign(s.webhook_secret, body)}).raise_for_status()
        ok = True
    except httpx.HTTPError:
        ok = False
    app.state.store.event(row["id"], "deliver", "webhook", ok)
