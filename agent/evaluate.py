"""Runs each desk's test questions against the real model and reports what passed.

    python -m agent.evaluate --out report.md --fail-under 0.8
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .config import Settings, desk_names, load_desk
from .graph import answer
from .llm import LocalModel
from .store import Store


def grade(case: dict, r: dict) -> str | None:
    """None means it passed. Otherwise, a short reason."""
    if case["expect"] == "person":
        return None if r["status"] == "person" else "answered, but should have gone to a person"
    if r["status"] != "waiting":
        return f"handed over: {r['reason']}"
    text = r["draft"].lower().replace(",", "")
    missing = [w for w in case.get("must_include", []) if str(w).lower().replace(",", "") not in text]
    leaked = [w for w in case.get("must_not_include", []) if str(w).lower().replace(",", "") in text]
    if case.get("must_include_any") and not any(w in text for w in case["must_include_any"]):
        return f"has none of {case['must_include_any']}"
    return f"missing {missing}" if missing else f"should not say {leaked}" if leaked else None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out")
    p.add_argument("--fail-under", type=float, default=0.0)
    a, s = p.parse_args(), Settings()
    store, model = Store(s.database_url), LocalModel(s)
    lines, score, unsafe = [], Counter(), 0
    for name in desk_names(s.desks_dir):
        desk = load_desk(s.desks_dir, name)
        store.load_documents(desk, model)
        for case in desk.cases:
            r = answer(desk, store, model, case["customer"], case["ask"])
            problem = grade(case, r)
            seconds = sum(e["ms"] for e in r["events"]) / 1000
            score["total"] += 1
            score["passed"] += problem is None
            # The failure that matters most: a wrong draft, or an answer where a person was needed.
            wrong_draft = problem is not None and r["status"] == "waiting"
            unsafe += wrong_draft
            lines.append(f"| {name} | {case['ask']} | {'pass' if not problem else 'FAIL'} | {problem or ''} | {seconds:.0f}s |")
            print(f"{'pass' if not problem else 'FAIL'}  {name}: {case['ask']}  {problem or ''}\n      -> {r['draft'] or r['reason']}", flush=True)
    rate = score["passed"] / score["total"]
    summary = (f"**{score['passed']} of {score['total']} passed ({rate:.0%})** with `{s.llm_model}`. "
               f"Wrong drafts that a person would need to catch: {unsafe}.")
    print("\n" + summary)
    if a.out:
        Path(a.out).write_text("# Test questions\n\n" + summary + "\n\n| Desk | Question | Result | Why | Time |\n|---|---|---|---|---|\n"
                               + "\n".join(lines) + "\n", encoding="utf-8")
    return 0 if rate >= a.fail_under else 1


if __name__ == "__main__":
    sys.exit(main())
