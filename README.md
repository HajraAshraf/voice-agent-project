# Voice support agent

An AI customer support agent you talk to in the browser. It will answer questions from a knowledge base and act on orders: tracking, cancelling and refunding.

**Status:** you can talk to the agent in LiveKit's test console. It can't look up orders yet, and the web page isn't connected to it. See the [roadmap](#roadmap).

## How it fits together

| Folder | Job | Built with |
| --- | --- | --- |
| `web/` | The page customers use to start a call and follow the transcript | Next.js, LiveKit components |
| `agent/` | A worker that joins each call, listens, decides and speaks | LiveKit Agents, with Deepgram, Gemma and Cartesia models |
| `backend/` | Login, orders, knowledge search and call records | FastAPI |
| `docker-compose.yml` | The local database | PostgreSQL 17, pgvector |

The browser and the worker meet in a LiveKit room. Only the backend touches the database, and it enforces the rules, such as who owns an order and what can be cancelled. The language model never decides those.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), [nvm](https://github.com/nvm-sh/nvm) and LiveKit's command-line tool (`brew install livekit-cli`). Start from this folder each time, and give the backend, web app and agent their own terminals.

Settings and database:

```bash
cp .env.example .env
docker compose up -d --wait
```

Backend, then open http://localhost:8000/health:

```bash
cd backend
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Web app, then open http://localhost:3000:

```bash
cd web
nvm install
corepack enable
pnpm install
pnpm dev
```

Agent, once the LiveKit keys are in `.env`:

```bash
cd agent
uv run --env-file ../.env lk agent dev --legacy-auth
```

It prints an **Agent console** link. Open that in a browser where you're signed in to LiveKit, and you can talk to the agent. `--legacy-auth` uses the keys in `.env`, so the tool itself needs no sign-in.

## Check it

The backend tests use the local database, so start that first.

```bash
(cd backend && uv run pytest && uv run ruff check .)
(cd agent && uv run ruff check .)
(cd web && pnpm lint && pnpm typecheck)
```

## Good to know

- LiveKit hosts the speech and language models, so its key is the only one the agent needs. All three are chosen in `agent/src/agent.py`.
- For the first 3 seconds it speaks in a call, the agent ignores the customer while echo cancellation settles. After that, it stops when interrupted but talks through short sounds like "uh huh".
- LiveKit keeps each call's recording and transcript for 30 days. Pass `record=False` to `session.start()` to turn that off.
- Python is pinned to 3.13, where every package we use has a ready-made build for Intel Macs.
- The database is on port 5434, because other PostgreSQL installs often take 5432 and 5433.

## Roadmap

- [x] Project skeleton
- [x] An agent you can talk to
- [ ] Demo customers and orders, login, and call tokens
- [ ] Live conversation and transcript on the web page
- [ ] Order status by voice, with a log of every tool call
- [ ] Cancellations with confirmation, and refunds
- [ ] Answers from uploaded PDFs, and memory across calls
- [ ] Human handoff, call analytics and latency tracking
- [ ] Deployment

## Credits

`web/` started from LiveKit's [agent-starter-react](https://github.com/livekit-examples/agent-starter-react), under the MIT licence in `web/LICENSE.livekit-starter`.
