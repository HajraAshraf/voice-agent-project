# Voice support agent

An AI customer support agent you talk to in the browser. It will answer questions from a knowledge base and act on orders: tracking, cancelling and refunding.

**Status:** log in on the web page, press Start call and talk to the agent, with a live transcript. The agent can't look up orders yet. See the [roadmap](#roadmap).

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
uv run python -m app.seed
uv run uvicorn app.main:app --reload
```

`app.seed` loads the demo customers and orders. Run it again any time to reset them: order dates are counted back from today, so Priya's laptop was always ordered "last week".

Web app, then open http://localhost:3000 and log in with a [demo account](#demo-accounts):

```bash
cd web
nvm install
corepack enable
pnpm install
pnpm dev
```

The web app passes every `/api/*` request on to the backend, so the browser only talks to `localhost:3000` and the login cookie just works. Set `BACKEND_URL` if the backend isn't on `http://localhost:8000`.

Agent, once the LiveKit keys are in `.env`:

```bash
cd agent
uv run --env-file ../.env lk agent dev --legacy-auth
```

Calls from the web page now reach it. It also prints an **Agent console** link: open that in a browser where you're signed in to LiveKit to talk to the agent without logging in. `--legacy-auth` uses the keys in `.env`, so the tool itself needs no sign-in.

The agent registers under the name in `LIVEKIT_AGENT_DEPLOYMENT` (`dev-local` in `.env.example`), and the backend sends calls to that same name. Keep it set, so the two always find each other and the console link stays the same between restarts.

## Demo accounts

Every demo customer's password is `voice-demo`. The login page lists them too, and clicking one fills it in.

| Email | Orders |
| --- | --- |
| priya@example.com | 451792: a laptop ordered 6 days ago, shipped with Blue Dart |
| rahul@example.com | 318460: headphones delivered 10 days ago. 318547: a phone case, not shipped yet |
| aisha@example.com | 207315: an induction cooktop delivered 45 days ago. 207388: an air fryer, cancelled |

Each Start call opens a new call, in a new LiveKit room that only that customer can join. To try the backend by hand, open http://localhost:8000/docs, use **POST /auth/login** with one of these, then **GET /orders** or **POST /calls**. A call returns a pass for a new LiveKit room that only that customer can join, and the agent is sent to the room with the call's ID.

## Check it

The backend tests use their own database, `voice_agent_test`, in the local PostgreSQL, so start that first. Your demo data isn't touched.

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
- Login is a cookie that page scripts can't read. Only a hash of it is stored, and passwords are stored as Argon2 hashes.
- A call pass is signed by the backend and lasts 15 minutes. The browser can read it but not change it, so it holds IDs only, and the agent can trust them. The backend ignores any room, identity or agent the browser asks for.
- The page checks the login on the server before it's sent, so a logged-out visitor never sees the call page. Opening the page doesn't start a call: only Start call does.

## Roadmap

- [x] Project skeleton
- [x] An agent you can talk to
- [x] Demo customers and orders, login, and call tokens
- [x] Live conversation and transcript on the web page
- [ ] Order status by voice, with a log of every tool call
- [ ] Cancellations with confirmation, and refunds
- [ ] Answers from uploaded PDFs, and memory across calls
- [ ] Human handoff, call analytics and latency tracking
- [ ] Deployment

## Credits

`web/` started from LiveKit's [agent-starter-react](https://github.com/livekit-examples/agent-starter-react), under the MIT licence in `web/LICENSE.livekit-starter`.
