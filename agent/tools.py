"""What the agent is allowed to do. It can read. It cannot send, book, pay or change anything."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from .config import Desk
from .store import Store


@dataclass
class Toolbox:
    desk: Desk
    store: Store
    model: object
    customer_id: str        # set by the signed-in channel, never by the model
    evidence: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    person_reason: str | None = None

    def definitions(self) -> list[dict]:
        def tool(name, description, props=None):
            props = props or {}
            return {"type": "function", "function": {"name": name, "description": description, "parameters": {
                "type": "object", "properties": props, "required": list(props)}}}
        text = {"type": "string"}
        tables = "; ".join(f"{t}: {', '.join(rows)}" for t, rows in self.desk.tables.items())
        return [
            tool("search_documents", "Search the company's policies and guides. Use this for rules, prices, fees and how things work.",
                 {"query": {**text, "description": "What to look for, in a few words"}}),
            tool("look_up", f"Read one row of a live table. Tables and keys: {tables}",
                 {"table": {**text, "enum": list(self.desk.tables)}, "key": text}),
            tool("get_my_record", "Read the record of the customer who is asking. It cannot read anyone else's."),
            tool("ask_a_person", "Hand over to a colleague when the documents do not answer the question.",
                 {"reason": text}),
        ]

    def run(self, name: str, args: dict | None) -> tuple[str, bool, int]:
        """Returns the result, whether it worked, and how long it took. Errors go back to the model as text."""
        started = time.perf_counter()
        try:
            if not isinstance(args, dict):
                raise ValueError("The arguments were not valid JSON")
            result = getattr(self, f"_{name}")(**args) if name in {
                "search_documents", "look_up", "get_my_record", "ask_a_person"} else None
            if result is None:
                raise ValueError(f"There is no tool called {name}")
            ok = True
        except (ValueError, TypeError, KeyError) as e:
            result, ok = f"Error: {e}", False
        return result, ok, int((time.perf_counter() - started) * 1000)

    def _keep(self, source: str, text: str) -> str:
        self.evidence.append(text)
        if source not in self.sources:
            self.sources.append(source)
        return text

    def _search_documents(self, query: str) -> str:
        rows = self.store.search(self.desk.name, query, self.model.embed([query], "search_query")[0])
        if not rows:
            return "Nothing found."
        return "\n\n".join(self._keep(r["source"], r["body"]) for r in rows)

    def _look_up(self, table: str, key: str) -> str:
        rows = self.desk.tables.get(table)
        if rows is None:
            raise ValueError(f"There is no table called {table}. Use one of: {', '.join(self.desk.tables)}")
        match = next((k for k in rows if k.lower() == str(key).strip().lower()), None)
        if match is None:
            raise ValueError(f"{table} has no row for {key}. Use one of: {', '.join(rows)}")
        return self._keep(f"{table} table", f"{match}: {json.dumps(rows[match], ensure_ascii=False)}")

    def _get_my_record(self) -> str:
        record = self.desk.customers.get(self.customer_id)
        if record is None:
            raise ValueError("This customer has no record")
        return self._keep("customer record", json.dumps(record, ensure_ascii=False))

    def _ask_a_person(self, reason: str) -> str:
        self.person_reason = str(reason)[:300] or "The agent asked for help"
        return "A colleague will take over."
