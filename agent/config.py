"""Settings and desk definitions. A desk is a folder: its rules, documents, records and test cases."""
from __future__ import annotations

import ipaddress
import json
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import yaml


def _env(name: str, default: str):
    return field(default_factory=lambda: os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    database_url: str = _env("DATABASE_URL", "postgresql://desk:desk@127.0.0.1:5432/desk")
    llm_url: str = _env("LLM_URL", "http://127.0.0.1:11434/v1")
    llm_model: str = _env("LLM_MODEL", "qwen2.5:7b")
    embed_url: str = _env("EMBED_URL", "")      # empty means the same server as the model
    embed_model: str = _env("EMBED_MODEL", "nomic-embed-text")
    desks_dir: str = _env("DESKS_DIR", "desks")
    staff_key: str = _env("STAFF_KEY", "")
    channel_key: str = _env("CHANNEL_KEY", "")
    webhook_url: str = _env("WEBHOOK_URL", "")
    webhook_secret: str = _env("WEBHOOK_SECRET", "")


class PublicModelError(RuntimeError):
    pass


def require_private(url: str) -> None:
    """Refuse to start if the model is on the public internet, so customer data cannot leave by mistake."""
    host = urlparse(url).hostname or ""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror as e:
        raise PublicModelError(f"Cannot find the model server {host}") from e
    for address in found:
        ip = ipaddress.ip_address(address)
        if not (ip.is_private or ip.is_loopback):
            raise PublicModelError(f"{host} is a public address. This desk only uses models on your own network.")


@dataclass(frozen=True)
class Desk:
    name: str
    title: str
    instructions: str
    escalate_words: list[str]      # topics that always go to a person
    tables: dict[str, dict]        # public look-ups, such as a timetable
    customers: dict[str, dict]     # private records, one per customer
    docs: dict[str, str]
    cases: list[dict]


def load_desk(root: str, name: str) -> Desk:
    folder = Path(root) / name
    if not name.isalnum() or not (folder / "desk.yaml").exists():
        raise KeyError(f"There is no desk called {name}")
    d = yaml.safe_load((folder / "desk.yaml").read_text(encoding="utf-8"))
    records = json.loads((folder / "records.json").read_text(encoding="utf-8"))
    cases = yaml.safe_load((folder / "cases.yaml").read_text(encoding="utf-8"))
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted((folder / "docs").glob("*.md"))}
    return Desk(name, d["title"], d["instructions"].strip(), d["escalate_words"], records["tables"],
                records["customers"], docs, cases)


def desk_names(root: str) -> list[str]:
    return sorted(p.parent.name for p in Path(root).glob("*/desk.yaml"))
