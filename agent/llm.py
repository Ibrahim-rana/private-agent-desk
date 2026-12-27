"""Talks to a model on your own server, using the OpenAI-style API that Ollama and vLLM both offer."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

import httpx

from .config import Settings, require_private


@dataclass
class Reply:
    text: str
    tool_calls: list[dict] = field(default_factory=list)    # [{"id", "name", "args"}]
    tokens_in: int = 0
    tokens_out: int = 0
    ms: int = 0


class LocalModel:
    def __init__(self, s: Settings):
        embed_url = s.embed_url or s.llm_url
        for url in {s.llm_url, embed_url}:
            require_private(url)
        self.model, self.embed_model = s.llm_model, s.embed_model
        self.http = httpx.Client(base_url=s.llm_url.rstrip("/"), timeout=600)
        self.embed_http = httpx.Client(base_url=embed_url.rstrip("/"), timeout=600)

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply:
        started = time.perf_counter()
        body = {"model": self.model, "messages": messages, "temperature": 0, "seed": 7, "max_tokens": 400}
        if tools:
            body["tools"] = tools
        r = self.http.post("/chat/completions", json=body)
        r.raise_for_status()
        data = r.json()
        message, usage = data["choices"][0]["message"], data.get("usage") or {}
        calls = []
        for c in message.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = None      # the tool layer reports this back to the model
            calls.append({"id": c.get("id") or f"call_{len(calls)}", "name": c["function"]["name"], "args": args})
        return Reply((message.get("content") or "").strip(), calls, usage.get("prompt_tokens", 0),
                     usage.get("completion_tokens", 0), int((time.perf_counter() - started) * 1000))

    def embed(self, texts: list[str], kind: str = "search_document") -> list[list[float]]:
        if self.embed_model.startswith("nomic-embed-text"):      # this model expects to be told what the text is for
            texts = [f"{kind}: {t}" for t in texts]
        r = self.embed_http.post("/embeddings", json={"model": self.embed_model, "input": texts})
        r.raise_for_status()
        return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
