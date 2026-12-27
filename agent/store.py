"""PostgreSQL: documents with vectors, enquiries, and one event per step so every answer can be explained."""
from __future__ import annotations

import re

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from .config import Desk

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS chunks(
  id bigserial PRIMARY KEY, desk text NOT NULL, source text NOT NULL, body text NOT NULL, embedding vector NOT NULL,
  words tsvector GENERATED ALWAYS AS (to_tsvector('english', body)) STORED);
CREATE INDEX IF NOT EXISTS chunks_words ON chunks USING gin(words);
CREATE TABLE IF NOT EXISTS enquiries(
  id bigserial PRIMARY KEY, desk text NOT NULL, customer_id text NOT NULL, question text NOT NULL,
  status text NOT NULL DEFAULT 'working'
    CHECK (status IN ('working','waiting','person','sent','rejected','failed')),
  draft text, final text, reason text, sources text[] NOT NULL DEFAULT '{}', evidence jsonb NOT NULL DEFAULT '[]',
  decided_by text, created_at timestamptz NOT NULL DEFAULT now(), decided_at timestamptz);
CREATE TABLE IF NOT EXISTS events(
  id bigserial PRIMARY KEY, enquiry_id bigint NOT NULL REFERENCES enquiries(id), kind text NOT NULL, name text NOT NULL,
  ok boolean NOT NULL, ms int NOT NULL DEFAULT 0, tokens_in int NOT NULL DEFAULT 0, tokens_out int NOT NULL DEFAULT 0,
  at timestamptz NOT NULL DEFAULT now());
"""


def split(text: str) -> list[str]:
    """One chunk per heading, with the document's title kept so each chunk makes sense alone."""
    title = text.strip().splitlines()[0].lstrip("# ").strip()
    parts = [p.strip() for p in re.split(r"\n(?=## )", text.strip())]
    return [p if i == 0 else f"{title}\n{p}" for i, p in enumerate(parts) if len(p.splitlines()) > 1]


class Store:
    def __init__(self, url: str):
        self.url = url
        with psycopg.connect(url) as c:
            c.execute(SCHEMA)

    def _connect(self):
        c = psycopg.connect(self.url, row_factory=dict_row)
        register_vector(c)
        return c

    def load_documents(self, desk: Desk, model) -> int:
        rows = [(name, body) for name, text in desk.docs.items() for body in split(text)]
        vectors = model.embed([body for _, body in rows])
        with self._connect() as c:      # one transaction, so a search never sees half a desk
            c.execute("DELETE FROM chunks WHERE desk=%s", (desk.name,))
            for (source, body), v in zip(rows, vectors):
                c.execute("INSERT INTO chunks(desk,source,body,embedding) VALUES(%s,%s,%s,%s)",
                          (desk.name, source, body, Vector(v)))
        return len(rows)

    def search(self, desk: str, query: str, vector: list[float], limit: int = 3) -> list[dict]:
        """Meaning and exact words together (reciprocal rank fusion), so product codes and synonyms both work."""
        sql = """
        WITH v AS (SELECT id, row_number() OVER (ORDER BY embedding <=> %(vec)s) r FROM chunks WHERE desk=%(desk)s
                   ORDER BY embedding <=> %(vec)s LIMIT 10),
             q AS (SELECT to_tsquery('english', NULLIF(replace(plainto_tsquery('english', %(q)s)::text, '&', '|'), '')) t),
             w AS (SELECT id, row_number() OVER (ORDER BY ts_rank(words, q.t) DESC) r FROM chunks, q
                   WHERE desk=%(desk)s AND words @@ q.t ORDER BY ts_rank(words, q.t) DESC LIMIT 10)
        SELECT c.source, c.body FROM chunks c LEFT JOIN v USING(id) LEFT JOIN w USING(id)
        WHERE v.id IS NOT NULL OR w.id IS NOT NULL
        ORDER BY COALESCE(1.0/(60+v.r),0) + COALESCE(1.0/(60+w.r),0) DESC, c.id LIMIT %(n)s"""
        with self._connect() as c:
            return c.execute(sql, {"vec": Vector(vector), "desk": desk, "q": query, "n": limit}).fetchall()

    # ---- enquiries
    def create(self, desk: str, customer_id: str, question: str) -> int:
        with self._connect() as c:
            return c.execute("INSERT INTO enquiries(desk,customer_id,question) VALUES(%s,%s,%s) RETURNING id",
                             (desk, customer_id, question)).fetchone()["id"]

    def finish(self, eid: int, status: str, draft: str | None, reason: str | None, sources: list[str], evidence: list[str]) -> None:
        with self._connect() as c:
            c.execute("UPDATE enquiries SET status=%s,draft=%s,reason=%s,sources=%s,evidence=%s WHERE id=%s",
                      (status, draft, reason, sources, psycopg.types.json.Jsonb(evidence), eid))

    def decide(self, eid: int, status: str, final: str | None, by: str) -> dict | None:
        """Only one person can decide. The WHERE clause makes a second click do nothing."""
        with self._connect() as c:
            return c.execute("UPDATE enquiries SET status=%s,final=%s,decided_by=%s,decided_at=now() "
                             "WHERE id=%s AND status IN ('waiting','person') RETURNING *", (status, final, by, eid)).fetchone()

    def get(self, eid: int) -> dict | None:
        with self._connect() as c:
            row = c.execute("SELECT * FROM enquiries WHERE id=%s", (eid,)).fetchone()
            if row:
                row["events"] = c.execute("SELECT kind,name,ok,ms,tokens_in,tokens_out FROM events WHERE enquiry_id=%s ORDER BY id",
                                          (eid,)).fetchall()
            return row

    def queue(self) -> list[dict]:
        with self._connect() as c:
            return c.execute("SELECT id,desk,customer_id,question,status,reason,created_at FROM enquiries "
                             "ORDER BY status IN ('waiting','person') DESC, id DESC LIMIT 100").fetchall()

    def event(self, eid: int, kind: str, name: str, ok: bool = True, ms: int = 0, tokens_in: int = 0, tokens_out: int = 0) -> None:
        with self._connect() as c:
            c.execute("INSERT INTO events(enquiry_id,kind,name,ok,ms,tokens_in,tokens_out) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                      (eid, kind, name, ok, ms, tokens_in, tokens_out))

    def export(self) -> list[dict]:
        """For the Spark job. No names, questions or answers leave this table, only what happened."""
        with self._connect() as c:
            return c.execute("SELECT e.id enquiry_id, e.desk, e.status, e.draft IS NOT NULL AS drafted, "
                             "COALESCE(e.final=e.draft,false) AS unchanged, "
                             "to_char(e.created_at AT TIME ZONE 'UTC','YYYY-MM-DD') AS day, v.kind, v.name, v.ok, v.ms, "
                             "v.tokens_in, v.tokens_out FROM events v JOIN enquiries e ON e.id=v.enquiry_id ORDER BY v.id").fetchall()
