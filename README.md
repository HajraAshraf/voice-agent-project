# Voice support agent

An AI customer support agent you talk to in the browser. It answers questions from the store's policy PDFs and acts on orders: it tracks them, cancels them and books returns with refunds, but only after the customer says yes.

**Status:** sign in on the web page, start a call and ask where your order is, or whether you can still return it. The agent looks up your orders, answers policy questions from the store's PDFs and names the policy it used, and remembers your earlier calls. It can cancel an order that hasn't shipped or start a return, reading the change back first and making it only after a clear yes. Every lookup and change is logged and shown on screen. See the [roadmap](#roadmap).

**Live demo:** [vaani-voice-support.vercel.app](https://vaani-voice-support.vercel.app). Sign in with one of the [demo accounts](#demo-accounts). Demo calls last up to 3 minutes.

## How it fits together

| Folder | Job | Built with |
| --- | --- | --- |
| `web/` | The support site: sign-in, your orders, and the call with its live transcript | Next.js, LiveKit components |
| `agent/` | A worker that joins each call, listens, decides and speaks | LiveKit Agents, with Deepgram, Gemma and Cartesia models |
| `backend/` | Login, orders, policy search over PDFs, call records and memory | FastAPI, pgvector, fastembed |
| `docker-compose.yml` | The local database | PostgreSQL 17, pgvector |

The browser and the worker meet in a LiveKit room. Only the backend touches the database, and it enforces the rules, such as who owns an order and what can be cancelled. The language model never decides those.

When the agent needs an order, it calls the backend's tool endpoint (`POST /agent/tools/{tool}`) with the call's ID and a key only the agent has. The backend works out the customer from the call, so the agent can only ever see that customer's orders, and it writes every tool call to the `tool_calls` table, whether it worked or not. The agent also sends a one-line summary of each lookup to the call page, which lists them under Account activity.

## How the answers are found

Store policies live in PDFs: four samples in `backend/app/knowledge/samples/` (returns, shipping, warranty, payments), plus any added on the [admin page](#admin-page). When a PDF is added, the backend reads it page by page, cuts it into overlapping passages of about 60 words, and stores each passage twice over in PostgreSQL:

- as a 384-number vector from [BGE-small](https://huggingface.co/BAAI/bge-small-en-v1.5), a small embedding model that runs inside the backend, so no API key is needed and no question leaves the server;
- in a full-text index, for exact words like "EMI" or "Vaani Protect".

When a caller asks a policy question, the agent calls the `search_help` tool. The backend ranks passages both ways (pgvector for meaning, Postgres full-text search for words), merges the two lists with reciprocal rank fusion, and returns the best 4 with their source, such as "Returns and refunds policy, page 1". Passages less similar to the question than a set cut-off are dropped, so an off-topic question gets no passages and the agent says it doesn't know instead of guessing.

**How well it works.** `backend/app/knowledge/eval_questions.json` holds 23 caller-style questions, some written the way speech-to-text writes them ("can i send back my head phones"), each with the page that answers it, plus 6 off-topic ones. `uv run python -m app.knowledge.evaluate` scores each kind of search:

| Search | Right page first | Right page in top 4 | MRR | Off-topic refused |
| --- | --- | --- | --- | --- |
| Vector only | 91% | 100% | 0.96 | 100% |
| Keyword only | 70% | 96% | 0.79 | 100% |
| Hybrid | 91% | 100% | 0.96 | 100% |

On these questions hybrid search ties vector search; keyword search is there for exact names and terms a small embedding model can blur. Passages of 60 words beat 80 and 120 (hybrid: 83% and 78% right page first). The cut-off turns away one real question, "my new laptop won't switch on at all", so the agent says it doesn't know rather than guess. The questions were written alongside the policies, so treat these as a regression check rather than a benchmark: `tests/test_retrieval.py` fails the build if hybrid search drops below 90% in the top 4.

## How changes are kept safe

Cancelling an order or booking a return moves money, so the language model can only *ask* for a change. The backend decides whether it's allowed and works out the refund, and only the customer's own yes makes it happen. Each check is in code, not in the prompt:

| Layer | What it stops |
| --- | --- |
| Two steps: `request_cancellation` / `request_return`, then `confirm_request` | A change made before the customer has heard it. The first step changes nothing and returns a sentence the agent reads back word for word: "Just to confirm: cancel order 5 2 9 1 0 4, boAt Airdopes 141 earbuds. 1,499 rupees will be refunded to your UPI account. Shall I go ahead?" |
| The yes is read from the transcript by the agent's code | The model saying "they agreed" when they didn't. The agent attaches whatever the customer said *after* the read-back, and the backend accepts only a clear yes ("yes", "go ahead", "haan"). "Yes, but the other one", "wait" or a question changes nothing. |
| The request ID stays in the agent's code | The model confirming an old or made-up request. It can only confirm the one it just read back. |
| The rules live in `backend/app/order_rules.py` | Cancelling a shipped order, or a return outside its window (10 days for electronics, 30 for most items, none for non-returnable items). The refusal comes with a reason to say aloud. |
| The backend computes the refund | A wrong amount. The model never sends one. Cash-on-delivery orders refund nothing on cancel and go to Vaani Wallet on return; returns after the first in a month pay a ₹49 pickup charge. |
| Requests belong to one call and last 5 minutes | Another call, or a stale request, confirming it. Only one change per order can be waiting at once. |
| The order row is locked, and each request has at most one refund | Double refunds. Confirming twice returns the first result. |
| Refunds over ₹10,000 wait for a person | A large payout without review. They go to the [admin page](#admin-page) queue, and the agent tells the customer. |
| At most 3 changes per call | A runaway loop. |

Every request, confirmation and refusal is a row in `tool_calls`. The call page shows a waiting request in amber ("waiting for your yes") until it's confirmed or dropped. `agent/tests/` checks with the real language model that the agent reads back and waits, that "no" changes nothing, and that being told to "just do it without asking" still doesn't skip the yes.

**Memory across calls.** When a call ends, the agent asks the language model for a one- or two-sentence note on what the customer asked about and how it was left, and the backend stores it with the call. At the start of the next call, the agent gets the customer's first name and the notes from their last 3 calls in 30 days, greets them by name and can pick up where they left off. Customers see these notes on the home page and can clear them with **Forget my past calls**.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), [nvm](https://github.com/nvm-sh/nvm) and LiveKit's command-line tool (`brew install livekit-cli`). Start from this folder each time, and give the backend, web app and agent their own terminals.

Settings and database:

```bash
cp .env.example .env
docker compose up -d --wait
```

Fill in the LiveKit keys, and set `AGENT_API_KEY` to a new random value (`openssl rand -hex 32`). The backend won't start without it.

Backend, then open http://localhost:8000/health:

```bash
cd backend
uv run alembic upgrade head
uv run python -m app.seed
uv run python -m app.knowledge.load_samples
uv run uvicorn app.main:app --reload
```

`app.knowledge.load_samples` loads the sample policy PDFs, and the first time it downloads the embedding model, about 70 MB. It skips PDFs already loaded, and the hosted backend runs it every time it starts. `app.seed` loads the demo customers and orders. Run it again any time to reset them: order dates are counted back from today, so Priya's laptop was always ordered "last week".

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

Calls from the web page now reach it. The agent reads `AGENT_API_KEY` and `BACKEND_URL` from `.env` when it starts, so restart it after changing them. It also prints an **Agent console** link: open that in a browser where you're signed in to LiveKit to talk to the agent without logging in. `--legacy-auth` uses the keys in `.env`, so the tool itself needs no sign-in.

The agent registers under the name in `LIVEKIT_AGENT_DEPLOYMENT` (`dev-local` in `.env.example`), and the backend sends calls to that same name. Keep it set, so the two always find each other and the console link stays the same between restarts.

## Demo accounts

Every demo customer's password is `voice-demo`. The login page lists them too, and clicking one fills it in.

| Email | Orders |
| --- | --- |
| priya@example.com | 529104: earbuds ordered yesterday, paid by UPI, not shipped yet. 451792: a laptop ordered 6 days ago, shipped with Blue Dart. 462038: two water bottles delivered 3 days ago |
| rahul@example.com | 318460: ₹26,990 headphones delivered 8 days ago. 318547: a phone case, cash on delivery, not shipped yet |
| aisha@example.com | 207315: an induction cooktop delivered 45 days ago. 207388: an air fryer, cancelled |

Each Start voice call opens a new call, in a new LiveKit room that only that customer can join. To try the backend by hand, open http://localhost:8000/docs, use **POST /auth/login** with one of these, then **GET /orders** or **POST /calls**. A call returns a pass for a new LiveKit room that only that customer can join, and the agent is sent to the room with the call's ID. After a call, **GET /calls/{call_id}/tool-calls** lists what the agent looked up during it.

Things to try on a call as Priya: "Where's my laptop?", "Which courier has it?", "What about order 318460?" (Rahul's, so the agent says it can't find it on her account), "How long do refunds take to reach my card?" and "What's your policy on lost luggage?" (not in the policies, so the agent says it doesn't know). Call again, and the agent greets her by name and remembers what she asked.

Changes to try: as Priya, "Cancel my earbuds" (read back, then say yes: the refund shows on the home page after the call), "Cancel my laptop" (already shipped, so it's refused) and "I want to return the water bottles". As Rahul, "Return my headphones, they hurt my ears" books a refund over ₹10,000, which waits on the admin page, and "Cancel the phone case" refunds nothing because it was cash on delivery. As Aisha, returning the cooktop is refused: its 30 days are up. **Reset demo orders** on the home page puts that customer's orders back.

## Admin page

Open `/admin` on the web app (http://localhost:3000/admin) to approve or reject refunds waiting for review, with the customer's reason and the exact words they said yes with, and to see the policy PDFs, upload a new one or remove an uploaded one. The agent can answer from a new PDF on the next question. It asks for `ADMIN_API_KEY`, which `.env.example` sets to `local-admin-key` for your own computer; on Render it's a random value on the service's Environment page. The key is kept only for that browser tab. PDFs need selectable text (scanned pages aren't read), up to 5 MB and 40 pages. The four samples can't be removed.

## Deploy it

The public demo runs on four free tiers. The web app forwards `/api/*` to the backend, so the login cookie stays on the web app's own domain.

| Part | Host | Set up from |
| --- | --- | --- |
| `web/` | Vercel | The Vercel dashboard |
| `backend/` | Render (free web service) | `render.yaml` and `backend/Dockerfile` |
| Database | Neon (PostgreSQL with pgvector) | The Neon dashboard |
| `agent/` | LiveKit Cloud agent hosting | `agent/Dockerfile`, with `lk agent create` |

Type every secret into the host's own dashboard or CLI, never into a committed file. Do the steps in this order:

1. **Neon.** Create a project (region: AWS Singapore) and copy its direct connection string. Change the start from `postgresql://` to `postgresql+psycopg://` and keep `?sslmode=require`. That's `DATABASE_URL`.
2. **Render.** New → Blueprint → this repository. Render reads `render.yaml`, which deploys from `main`, and asks for:
   - `DATABASE_URL` from step 1
   - `LIVEKIT_URL`, `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` from your LiveKit project

   Render makes `AGENT_API_KEY` and `ADMIN_API_KEY` itself; copy it from the service's Environment page for step 4. When the deploy finishes, `https://<your-service>.onrender.com/health` should show `"status": "ok"`. The container brings the database up to date each time it starts.
3. **Demo data.** On GitHub, go to Settings → Secrets and variables → Actions and add `DATABASE_URL`. Then go to Actions → Reset demo data → Run workflow. It runs again every Monday, so order dates stay recent. GitHub pauses scheduled workflows after 60 days without commits; run it by hand then.
4. **LiveKit agent.** In `agent/`, create `.env.production` (ignored by git) with two lines:

   ```
   AGENT_API_KEY=<the value from Render>
   BACKEND_URL=https://<your-service>.onrender.com
   ```

   Then run `lk agent create`. It offers to load that file as the agent's secrets, builds `agent/Dockerfile` on LiveKit Cloud, and writes `livekit.toml`, which holds IDs only and should be committed. Later releases are `lk agent deploy`. Change secrets with `lk agent update-secrets --secrets-file .env.production`.
5. **Vercel.** Import the repository, set the root directory to `web` and add `BACKEND_URL=https://<your-service>.onrender.com`. Rename the project to choose the link, for example `vaani-support.vercel.app`.
6. **Keep the backend awake.** Render's free tier sleeps after 15 idle minutes and takes about a minute to wake. A free UptimeRobot monitor on `/health` every 5 minutes keeps it awake most of the time.

The hosted agent registers as LiveKit's `production` deployment, which the backend calls when `LIVEKIT_AGENT_DEPLOYMENT` is empty. Your local `.env` keeps `dev-local`, so `lk agent dev` on your machine never takes calls from the public site.

**Limits.** The free LiveKit plan includes only about an hour of speech and AI model use a month, so the backend limits calls. Change these in Render's environment:

| Setting | Default | What it does |
| --- | --- | --- |
| `MAX_CALL_SECONDS` | 180 | The agent warns 30 seconds before the end, then says goodbye and hangs up. |
| `CALLS_PER_CUSTOMER_PER_DAY` | 3 | Calls one demo account can start per day (UTC). |
| `CALLS_PER_DAY` | 10 | Calls the whole site can start per day (UTC). |

## Check it

The backend tests use their own database, `voice_agent_test`, in the local PostgreSQL, so start that first. Your demo data isn't touched. The agent tests call the real language model through LiveKit, so they need the LiveKit keys in the project's `.env`, and skip without them.

```bash
(cd backend && uv run pytest && uv run ruff check .)
(cd agent && uv run ruff check . && uv run pytest)
(cd web && pnpm lint && pnpm typecheck)
```

## Good to know

- LiveKit hosts the speech and language models, so its key is the only one the agent needs. All three are chosen in `agent/src/agent.py`.
- For the first 3 seconds it speaks in a call, the agent ignores the customer while echo cancellation settles. After that, it stops when interrupted but talks through short sounds like "uh huh".
- LiveKit keeps each call's recording and transcript for 30 days. Pass `record=False` to `session.start()` to turn that off.
- Python is pinned to 3.13, where every package we use has a ready-made build for Intel Macs. Newer onnxruntime releases (which run the embedding model) have no Intel Mac build, so `[tool.uv] required-environments` in `backend/pyproject.toml` makes uv pick versions that install on both Intel Macs and Render's Linux.
- The embedding model is baked into the backend's Docker image. On Render's free 512 MB, the backend uses about 310 MB with it loaded.
- The database is on port 5434, because other PostgreSQL installs often take 5432 and 5433.
- Login is a cookie that page scripts can't read. Only a hash of it is stored, and passwords are stored as Argon2 hashes.
- A call pass is signed by the backend and lasts 15 minutes. The browser can read it but not change it, so it holds IDs only, and the agent can trust them. The backend ignores any room, identity or agent the browser asks for.
- The page checks the login on the server before it's sent, so a logged-out visitor never sees the call page. Opening the page doesn't start a call: only Start voice call does.
- The agent's tools take an order number however speech-to-text writes it ("451 792", "4-5-1-7-9-2"). An order that isn't the caller's gets the same answer as one that doesn't exist, so the agent can't confirm that someone else's order number is real.
- When a call ends, the agent tells the backend, with its note for next time, and no tool can be used on that call afterwards. A summary that fails or takes over 8 seconds is skipped; the call still ends normally.
- Calls have a time limit and a daily limit (see [Deploy it](#deploy-it)). The call page counts down the time left, and a refused call says why. Calls from LiveKit's own console have no time limit.
- The store is called Vaani, a made-up name. The web pages take it from `web/lib/brand.ts`; the backend's refund wording (`order_rules.py`, `agent_tools.py`) and the sample policies (`backend/app/knowledge/samples/*.md`, rebuilt with `uv run python -m app.knowledge.make_samples`) name it too.

## Roadmap

- [x] Project skeleton
- [x] An agent you can talk to
- [x] Demo customers and orders, login, and call tokens
- [x] Live conversation and transcript on the web page
- [x] A branded support site: sign-in, your orders, and a call page with lookups shown as they happen
- [x] Order status by voice, with a log of every tool call
- [x] Cancellations and returns with confirmation, and refunds
- [x] Answers from uploaded PDFs, and memory across calls
- [ ] Human handoff, call analytics and latency tracking
- [x] Deployment

## Credits

`web/` started from LiveKit's [agent-starter-react](https://github.com/livekit-examples/agent-starter-react), under the MIT licence in `web/LICENSE.livekit-starter`.
