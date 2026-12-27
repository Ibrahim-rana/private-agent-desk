import hashlib
import os

import psycopg
import pytest

from agent.config import load_desk
from agent.llm import Reply
from agent.store import Store

URL = os.getenv("TEST_DATABASE_URL", "postgresql://desk:desk@127.0.0.1:5432/desk")


class ScriptedModel:
    """Plays back fixed replies, so the rules around the model can be tested exactly."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def chat(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return Reply(r) if isinstance(r, str) else Reply("", [{"id": "c1", "name": r[0], "args": r[1]}], 100, 10, 5)

    def embed(self, texts, kind="search_document"):
        """Same words, similar vector. Enough to test the search without a real model."""
        out = []
        for t in texts:
            v = [0.001] * 64
            for w in t.lower().split():
                v[int(hashlib.md5(w.strip(".,?").encode()).hexdigest(), 16) % 64] += 1
            out.append(v)
        return out


@pytest.fixture
def store():
    with psycopg.connect(URL) as c:
        c.execute("DROP TABLE IF EXISTS events, enquiries, chunks CASCADE")
    return Store(URL)


@pytest.fixture
def tutoring(store):
    d = load_desk("desks", "tutoring")
    store.load_documents(d, ScriptedModel(""))
    return d


@pytest.fixture
def brokerage(store):
    d = load_desk("desks", "brokerage")
    store.load_documents(d, ScriptedModel(""))
    return d
