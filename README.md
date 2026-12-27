# Private Agent Desk

An AI agent that answers customer questions from a company's own documents and records, **runs entirely on the
company's own server**, and **never sends anything until a person approves it**.

The same agent runs two demo desks: a tutoring centre and a stock brokerage. Both are invented. A new desk is a folder
of documents, records and test questions. No code changes.

## How it works

```
Customer's message
   |
Screen ......... refunds, complaints, "should I buy" and similar go straight to a person
   |
Agent .......... a local model picks tools: search documents, look up a table, read this customer's record
   |
Check .......... plain code stops any draft with a number the agent did not actually read
   |
Person ......... approves, edits or rejects it on the Next.js screen, next to everything the agent read
   |
Signed webhook . passes the approved reply to the company's email or WhatsApp system
```

| Part | Built with |
|---|---|
| Agent | Python, LangGraph, FastAPI, tool calling |
| Model | Qwen 2.5 on Ollama, through the OpenAI-style API |
| Search | PostgreSQL with pgvector, combining meaning and exact words |
| Approval screen | Next.js, React, TypeScript, server actions |
| Daily metrics | Apache Spark (PySpark) |
| Packaging | Docker Compose, GitHub Actions |

## Run it

You need Docker, about 8 GB of free memory and 4 GB of disk.

```bash
cp env.example .env        # then change every value
docker compose up --build
```

Open http://localhost:3000. Sign in with any name and your `DESK_PASSWORD`. Then add a question:

```bash
curl -X POST localhost:8000/enquiries -H "X-Channel-Key: $CHANNEL_KEY" -H "Content-Type: application/json" \
  -d '{"desk": "tutoring", "customer_id": "P-101", "question": "How much is an online lesson?"}'
```

## How well does it work?

<!--RESULTS-->
Each desk has 12 test questions, including ones that must go to a person and one that tries to read another customer's
balance. GitHub Actions starts everything with Docker, runs all 24 against the real model, and fails below 80%.

```bash
docker compose exec agent python -m agent.evaluate      # the same test on your machine
```

## Decisions worth explaining

- **The model cannot reach the internet.** Its container is on a network with no way out, which the tests check. The
  agent also refuses to start if the model's address is public.
- **The model never chooses whose record to read.** The customer's ID comes from the signed-in channel. The tool takes
  no ID, so asking about someone else's account gets nothing.
- **The agent can only read.** It has no tool to send, book, pay or change anything.
- **Code checks the model, not another model.** Every number in a draft must appear in something the agent read. It gets
  one chance to fix it, then a person takes over.
- **A failure never loses a question.** If the model breaks or loops, the question goes to a person.
- **Two people cannot answer the same question.** The database accepts only the first decision.

## Daily metrics

```bash
docker compose exec agent python -m agent.export /tmp/events.jsonl
docker compose cp agent:/tmp/events.jsonl .
pip install pyspark && python analytics/daily_metrics.py events.jsonl metrics      # needs Java 17
```

The Spark job shows, per desk and day, how many questions were handed over, how many drafts were sent unchanged, how
many the checks stopped, and how slow the model was. The export holds no names, questions or answers.

## Tests

```bash
pip install -r requirements.txt -r requirements-dev.txt && pytest      # needs PostgreSQL with pgvector
```

26 tests cover the rules around the model with fixed replies: invented prices, reading another customer's data, bad
tool calls, endless loops, keys, double approvals and the Spark numbers.

## Limits

- It is a learning project with invented companies. It has not been used by real customers.
- The number check catches wrong figures, not wrong words. That is why a person reads every draft.
- A small model on an ordinary processor is slow. A graphics card or a vLLM server would be faster. vLLM offers the same
  API, but I have only tested Ollama.
- The screen uses one shared password. A real one would use the company's own sign-in.
- Spark is far more than this much data needs. It is here to show the job would scale.

Built with AI assistance (Claude).
