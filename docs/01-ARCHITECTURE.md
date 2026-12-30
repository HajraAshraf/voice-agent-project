# Architecture: Meridian voice support agent

> Describes the code as of commit `77d5fd3` (30 December 2026): order lookups, answers from the
> store's policy PDFs (RAG), memory across calls, and cancellations and returns with refunds
> after a spoken yes.

This is the full technical map of the project: what each part does, how the parts talk to each
other, what happens during a call from the first click to the hang-up, how data is stored, how
it is secured and how it is deployed.

Companion documents:

- [02-PROJECT-GUIDE-AND-INTERVIEW-QA.md](02-PROJECT-GUIDE-AND-INTERVIEW-QA.md): the project in plain words, plus likely interview questions with short answers.
- [03-AI-CONCEPTS.md](03-AI-CONCEPTS.md): every AI and voice concept the project uses, where it lives in the code and how it is used.

---

## Contents

1. [What the system does](#1-what-the-system-does)
2. [The big picture](#2-the-big-picture)
3. [Technology stack](#3-technology-stack)
4. [Repository layout](#4-repository-layout)
5. [Component 1: the web app (`web/`)](#5-component-1-the-web-app-web)
6. [Component 2: the backend API (`backend/`)](#6-component-2-the-backend-api-backend)
7. [Component 3: the voice agent worker (`agent/`)](#7-component-3-the-voice-agent-worker-agent)
8. [Component 4: LiveKit Cloud (media + AI inference)](#8-component-4-livekit-cloud-media--ai-inference)
9. [Component 5: the database](#9-component-5-the-database)
10. [End-to-end flows (sequence diagrams)](#10-end-to-end-flows-sequence-diagrams)
11. [API reference](#11-api-reference)
12. [Security model](#12-security-model)
13. [Cost control and demo limits](#13-cost-control-and-demo-limits)
14. [Error handling and resilience](#14-error-handling-and-resilience)
15. [Configuration](#15-configuration)
16. [Deployment architecture](#16-deployment-architecture)
17. [Local development](#17-local-development)
18. [Testing strategy](#18-testing-strategy)
19. [Key design decisions and trade-offs](#19-key-design-decisions-and-trade-offs)
20. [Known limits and roadmap](#20-known-limits-and-roadmap)

---

## 1. What the system does

**Meridian Support** is an AI customer-support line for a made-up online store called Meridian
Market. A customer signs in on a website, presses **Start voice call**, and talks out loud to an
AI assistant in the browser. The assistant:

- listens (speech-to-text),
- understands and decides what to do (a large language model),
- looks up the customer's real orders through secure backend "tools",
- answers policy questions from the store's PDFs, naming the policy it used (retrieval-augmented
  generation, [§6.5](#65-the-knowledge-base-rag-over-policy-pdfs)),
- cancels an order or books a return, with a refund, but only after reading the change back and
  hearing the customer's own clear yes ([§6.6](#66-changing-orders-safely)),
- remembers the customer's last few calls and greets returning callers by name
  ([§6.7](#67-memory-across-calls)),
- answers out loud (text-to-speech),
- and can be interrupted mid-sentence, like a real person.

While talking, the page shows a **live transcript**, a **countdown timer**, and an
**Account activity** panel that lists every lookup and change the assistant made on the account
(a change waiting for the customer's yes shows in amber). Every tool use is also written to an
audit table in the database. Staff use a separate `/admin` page to approve large refunds and to
add or remove policy PDFs.

What it can do today: order status, items, dates, expected delivery, courier, tracking number,
"is it late?", listing recent orders, policy answers from PDFs, memory of earlier calls, and
cancellations and returns with refunds after a spoken yes. What it deliberately cannot do yet: change addresses, handle damaged items or hand
off to a human (it says so plainly).

---

## 2. The big picture

Four running parts, plus a database:

```mermaid
flowchart LR
    subgraph Browser["Customer's or staff browser"]
        UI["Next.js pages<br/>(React 19, incl. /admin)"]
        LKC["LiveKit client SDK<br/>(WebRTC)"]
    end

    subgraph Vercel["Vercel"]
        NEXT["Next.js server<br/>SSR + /api/* proxy"]
    end

    subgraph Render["Render"]
        API["FastAPI backend<br/>auth · orders · calls · agent tools<br/>knowledge base · order rules · admin"]
        EMB["BGE-small embedding model<br/>(runs inside the backend)"]
    end

    subgraph Neon["Neon"]
        DB[("PostgreSQL 17<br/>+ pgvector")]
    end

    subgraph LiveKit["LiveKit Cloud"]
        SFU["Media server (SFU)<br/>rooms, audio, data"]
        INF["LiveKit Inference<br/>Deepgram STT · Gemma LLM · Cartesia TTS"]
        WORKER["Agent worker<br/>(Python, LiveKit Agents)"]
    end

    UI -- "HTTPS /api/*<br/>(session cookie)" --> NEXT
    NEXT -- "rewrite to backend" --> API
    API -- "SQL (async)" --> DB
    API -- "embed questions + passages" --> EMB
    API -- "signs room pass (JWT)<br/>+ agent dispatch" --> LKC
    LKC <-- "WebRTC audio + text streams" --> SFU
    SFU <-- "audio + data" --> WORKER
    WORKER <-- "streaming STT / LLM / TTS" --> INF
    WORKER -- "HTTPS /agent/tools/*, /agent/calls/*<br/>(Bearer AGENT_API_KEY)" --> API
```

The single most important rule of the design:

> **The language model never touches the database and never decides business rules.**
> The agent can only call the backend's narrow agent endpoints (run a tool, read the call's
> context, report the call ended), and the backend works out *whose* data to show from the call
> ID. Ownership, validation, cancellation and return rules, refund amounts and logging all happen
> in ordinary, tested Python code. The model can *ask* for a change; only the customer's own
> words, checked by code, can make it happen.

### Responsibilities at a glance

| Part | Runs on | Owns | Never does |
| --- | --- | --- | --- |
| Web app (`web/`) | Vercel | Pages, login form, call UI, transcript, activity panel, remembered calls, admin page | Talk to the DB; choose a room or identity |
| Backend (`backend/`) | Render | Login, sessions, orders, call creation, room passes, agent tools, audit log, limits, knowledge base (PDF ingest, embeddings, hybrid search), order rules and refunds, call memory, admin API | Handle audio; trust the model's word that a customer agreed |
| Agent worker (`agent/`) | LiveKit Cloud | The conversation: listening, deciding, tool calls, speaking, time limit, the pending change and the customer's reply to it, the end-of-call summary | Read the DB directly; trust anything except the signed call metadata |
| LiveKit Cloud | LiveKit | Real-time audio rooms, agent dispatch, hosted STT/LLM/TTS models | Business logic |
| PostgreSQL | Neon (prod), Docker (local) | All persistent data | — |

---

## 3. Technology stack

| Layer | Technology | Version / detail | Why it was chosen |
| --- | --- | --- | --- |
| Frontend framework | Next.js (App Router) | 15.5, React 19, TypeScript 5 | Server-side rendering for login checks; built-in rewrites to proxy the API |
| Styling | Tailwind CSS 4, shadcn/Radix UI, Phosphor icons, `motion` | — | Fast, consistent UI |
| Real-time client | `livekit-client`, `@livekit/components-react` | 2.x | WebRTC rooms, agent state, transcripts, text streams |
| Starter | LiveKit `agent-starter-react` | MIT | Ready-made audio visualizers, control bar, transcript components |
| Backend framework | FastAPI | 0.168+ | Async, typed, automatic OpenAPI docs at `/docs` |
| ORM / DB driver | SQLAlchemy 2 (async) + psycopg 3 | — | Async queries, typed models |
| Migrations | Alembic | 1.20+ | Versioned schema changes (`0001`→`0005`) |
| Settings | pydantic-settings | — | Typed env vars, fails fast if a secret is missing |
| Password hashing | Argon2 (`argon2-cffi`) | — | Modern memory-hard password hash |
| LiveKit server SDK | `livekit-api` | 2.x | Signs room access tokens (JWT) and agent dispatch |
| Voice agent framework | LiveKit Agents (Python) | 1.9.6 | Handles the audio pipeline, turn-taking, interruptions, tool calling |
| Speech-to-text | Deepgram **Flux** (`deepgram/flux-general-en`) | via LiveKit Inference | Streaming STT with built-in end-of-turn detection |
| Language model | Google **Gemma 4 31B instruct** (`google/gemma-4-31b-it`) | via LiveKit Inference | Open-weights model with function calling |
| Text-to-speech | Cartesia **Sonic 3.6**, voice "Jacqueline" | via LiveKit Inference | Low-latency natural voice |
| HTTP client (agent→backend) | httpx (async) | 5-second timeout | Async, timeouts |
| Database | PostgreSQL 17 + pgvector | Docker locally, Neon in prod | Relational data, vector search (HNSW index) and full-text search in one database |
| Embeddings | `fastembed` running BAAI **BGE-small-en-v1.5** | 384 dimensions, ONNX, CPU | Runs inside the backend: no API key, no question leaves the server, about 70 MB |
| PDF reading | `pypdf` | — | Text page by page, so every passage knows its page |
| Sample PDFs | `fpdf2` (dev only) | — | `make_samples.py` turns the Markdown policies into PDFs |
| Python tooling | uv, ruff, pytest, pytest-asyncio | Python 3.13 | Fast installs, lockfiles, lint, tests |
| JS tooling | pnpm 9, Node 24, ESLint, Prettier | — | — |
| Containers | Docker (multi-stage, non-root) | — | Backend on Render, agent on LiveKit Cloud |
| Hosting | Vercel, Render, Neon, LiveKit Cloud | free tiers | Zero-cost public demo |
| Automation | GitHub Actions | weekly cron | Resets demo data so dates stay "recent" |

---

## 4. Repository layout

```
voice-agent/
├── README.md                     Setup, run, deploy, demo accounts, roadmap
├── .env.example                  All settings, shared by backend and agent locally
├── docker-compose.yml            Local PostgreSQL 17 + pgvector on 127.0.0.1:5434
├── render.yaml                   Render Blueprint for the backend
├── .github/workflows/
│   └── reset-demo-data.yml       Weekly: migrate + re-seed the hosted database
│
├── agent/                        THE VOICE AGENT (Python worker)
│   ├── src/agent.py              Session setup, prompt, tools, pending change, memory notes,
│   │                             end-of-call summary, time limit, greeting
│   ├── src/backend.py            HTTP client for the backend's agent endpoints
│   ├── tests/test_order_changes.py  Turn tests with the real LLM and a fake backend
│   ├── Dockerfile                Built by LiveKit Cloud on `lk agent deploy`
│   ├── livekit.toml              LiveKit Cloud project + agent IDs (no secrets)
│   └── pyproject.toml / uv.lock
│
├── backend/                      THE API (FastAPI)
│   ├── app/main.py               App, routers, /health
│   ├── app/config.py             Typed settings from env / .env
│   ├── app/database.py           Async engine + session dependency
│   ├── app/models.py             Tables (SQLAlchemy models)
│   ├── app/auth.py               Login, logout, /me, cookie sessions
│   ├── app/orders.py             GET /orders (own orders only), POST /orders/reset (demo)
│   ├── app/calls.py              POST /calls (room pass + agent dispatch), call log,
│   │                             remembered calls and "forget my past calls"
│   ├── app/agent_tools.py        POST /agent/tools/{tool} (7 tools), call context, call-ended,
│   │                             audit log, the two-step change flow
│   ├── app/order_rules.py        Cancel/return rules, refund maths, is_clear_yes
│   ├── app/admin.py              Admin API: policy PDFs, refund review queue
│   ├── app/knowledge/
│   │   ├── embeddings.py         BGE-small via fastembed (passages vs queries)
│   │   ├── ingest.py             PDF → pages → 60-word overlapping passages → vectors → DB
│   │   ├── search.py             Hybrid search: pgvector + full-text, fused with RRF
│   │   ├── load_samples.py       Loads the sample PDFs (runs on every server start)
│   │   ├── make_samples.py       Markdown → PDF for the samples (dev only)
│   │   ├── evaluate.py           Retrieval eval: hit@1, hit@4, MRR, off-topic refusals
│   │   ├── eval_questions.json   23 answerable + 6 off-topic test questions
│   │   └── samples/              4 policies: returns, shipping, warranty, payments (.md + .pdf)
│   ├── app/seed.py               Demo customers & orders (dates relative to today)
│   ├── migrations/versions/      0001 pgvector · 0002 core tables · 0003 tool_calls ·
│   │                             0004 knowledge + memory · 0005 order actions
│   ├── tests/                    89 async tests on a throwaway database
│   └── Dockerfile                Bakes in the embedding model; runs migrations, loads
│                                 samples, then uvicorn
│
└── web/                          THE WEBSITE (Next.js)
    ├── app/page.tsx              Home/call page (server-checks login first)
    ├── app/login/page.tsx        Sign-in page
    ├── app/admin/page.tsx        Staff page: refund review + policy PDFs (admin key)
    ├── next.config.ts            /api/* → backend rewrite
    ├── lib/                      backend URL, brand, formatting, server-side fetchers
    ├── components/app/           Project-specific UI (login, home, call, orders, remembered
    │                             calls, reset orders, admin documents and refunds)
    ├── components/agents-ui/     LiveKit starter components (visualizers, transcript, controls)
    ├── components/ui/            shadcn primitives
    └── hooks/                    Agent error toasts, debug, visualizer hooks
```

---

## 5. Component 1: the web app (`web/`)

### 5.1 Pages

| Route | File | Rendered | What it does |
| --- | --- | --- | --- |
| `/login` | `app/login/page.tsx` | Server | Calls `getLogin()`; if already logged in, redirects to `/`. Shows brand panel, login form, demo accounts. |
| `/` | `app/page.tsx` | Server | Calls `getLogin()`; logged-out → redirect to `/login`; backend down → friendly alert; otherwise fetches orders and remembered calls on the server (in parallel) and renders `CallScreen`. |
| `/admin` | `app/admin/page.tsx` | Server shell, client content | Staff page, not linked from the customer site and marked `noindex`. Asks for the admin key, then shows the refund review queue and the policy PDFs. |

**Server-side login check.** `lib/login.ts` reads the `session` cookie on the Next.js server and
calls the backend's `/auth/me`. The browser never sees the call page unless the backend
confirmed the session. It forwards *only* the session cookie, not any other cookie.

### 5.2 The `/api/*` proxy (same-origin cookie)

`next.config.ts` rewrites `/api/:path*` → `${BACKEND_URL}/:path*`. Consequences:

- The browser only ever talks to the web app's own domain.
- The login cookie is a **first-party** cookie of the web app, so it works with
  `SameSite=Lax`, `HttpOnly`, and no CORS configuration is needed.
- The backend URL can change without touching browser code.

### 5.3 Main client components

```mermaid
flowchart TD
    Page["app/page.tsx (server)"] --> CallScreen["CallScreen (client)<br/>inCall state, logout, toasts"]
    CallScreen -->|inCall = false| HomeView["HomeView<br/>Start voice call · suggestions · OrderList"]
    CallScreen -->|inCall = true| Call["Call<br/>gets pass, starts LiveKit session"]
    Call --> Provider["AgentSessionProvider"]
    Provider --> CallView["CallView<br/>status · timer · visualizer · controls<br/>Account activity · Live transcript"]
    Provider --> StartAudio["StartAudioButton<br/>(browser autoplay unlock)"]
```

- **`LoginForm`** (`components/app/login-form.tsx`): posts to `/api/auth/login`. Because the
  free backend host sleeps, it **retries for up to 90 seconds** (every 3 s) on network errors or
  502/503/504 and shows "Starting up, this can take a minute…". A 401 shows "email and password
  don't match". Clicking a demo account fills in its email and the demo password.
- **`HomeView`**: greeting, the call card, **"Try asking" suggestions generated from the
  customer's own orders** (e.g. "Where is my order 451792?"), the order list, **Reset demo
  orders** and **Your recent conversations**.
- **`OrderList`**: each order's status (including "Return requested"), items, payment method and
  any refunds: "Refund of ₹1,499 on its way to your UPI account", "pending review" or "declined
  after review".
- **`ResetOrders`**: `POST /api/orders/reset` puts the demo customer's orders back as the seed
  made them, so the next visitor can try cancelling and returning too.
- **`RecentConversations`**: the notes the agent wrote at the end of earlier calls (what it will
  remember next time), from `GET /api/calls/recent`. Because the note is written a few seconds
  after hang-up, it checks again 4 s and 10 s after a call. **Forget my past calls** sends
  `DELETE /api/calls/summaries`.
- **`AdminDocuments`** and **`AdminRefunds`** (on `/admin`): the admin key is typed once and
  kept in `sessionStorage` (that tab only) and sent as `Authorization: Bearer`. Refunds waiting
  for review show the order, items, reason and the customer's exact words, with Approve and
  Reject. Documents list title, pages, passages and source, with upload (PDF) and delete (uploads
  only).
- **`Call`** (`components/app/call.tsx`): the heart of the client call logic.
  - Builds a `TokenSource.custom(...)` that calls `POST /api/calls` to get a pass.
  - LiveKit asks the token source **more than once** (to warm up, then to join), so the pass
    promise is **memoised in a ref** — otherwise each ask would create a new call and room.
  - A `started` ref guards against React's development double-run of effects (which would
    otherwise start two calls).
  - Maps failures to human messages: 429 → "Demo call limit reached" (with the backend's
    reason), 401 → "Please log in again", `NotAllowedError` → "Microphone blocked",
    `NotFoundError` → "No microphone found".
  - `CallScreen` mounts a **fresh `<Call>` per call**, so every call gets a new pass and room.
- **`CallView`** (`components/app/call-view.tsx`):
  - Agent state from `useAgent()` → "Listening", "Looking into it…", "Speaking".
  - Audio bar visualizer driven by the agent's audio track.
  - Control bar: leave, microphone toggle, **chat (type instead of speak)**; camera and screen
    share are disabled.
  - **Countdown**: `max_call_seconds` from the pass minus seconds since connect; turns amber in
    the last 30 seconds.
  - **Account activity**: `useTextStream('support.activity')` receives JSON messages the agent
    sends after each tool call and shows ✓/✗ + summary + time. A successful
    `request_cancellation` / `request_return` shows an amber hourglass instead of a tick: the
    change is only waiting for the customer's yes.
  - **Live transcript**: `useSessionMessages()` merges the user's and agent's transcriptions
    (and typed chat) into one scrolling conversation.
- **`useAgentErrors`**: if the agent enters the `failed` state, shows a toast with reasons and
  ends the session.

### 5.4 Branding

`lib/brand.ts` holds the store name ("Meridian", "Meridian Market", "Meridian Support"); every
page reads it.

---

## 6. Component 2: the backend API (`backend/`)

A FastAPI app (`app/main.py`) with five routers (auth, orders, calls, agent, admin) and a health
check. On start-up a `lifespan` hook loads the embedding model in a background thread, so the
first policy question of the day doesn't wait for it while the server already answers requests.

### 6.1 Modules

| Module | Responsibility |
| --- | --- |
| `config.py` | `Settings` (pydantic-settings). Reads env vars, or the project-root `.env` locally. Required: `DATABASE_URL`, `LIVEKIT_URL/API_KEY/API_SECRET`, `AGENT_API_KEY`. The app refuses to start if any is missing. Optional: `ADMIN_API_KEY` (empty = admin API off), demo limits, and the order-change limits (`refund_review_above_rupees` 10,000, `request_minutes` 5, `actions_per_call` 3). |
| `database.py` | `create_async_engine(..., pool_pre_ping=True)`, `async_sessionmaker`, and `SessionDep` — a FastAPI dependency that yields one DB session per request. |
| `models.py` | SQLAlchemy 2 typed models (see [§9](#9-component-5-the-database)). |
| `auth.py` | Email + password login, Argon2 verification, session token in an HttpOnly cookie, `current_customer` dependency (`CurrentCustomer`) used by every customer route. |
| `orders.py` | `GET /orders`: the logged-in customer's orders, newest first, with items and refunds (eager-loaded with `selectinload`). `POST /orders/reset`: puts a *demo* customer's orders back as the seed made them; anyone else's are never touched. |
| `calls.py` | `POST /calls`: checks daily limits, creates a `Call` row, names a fresh room, signs the LiveKit pass with an embedded agent dispatch. `GET /calls/{id}/tool-calls`: the customer's own call audit log. `GET /calls/recent`: the last 5 calls the agent remembers. `DELETE /calls/summaries`: forget them (the call rows stay, because the daily limit counts them). |
| `agent_tools.py` | `POST /agent/tools/{tool}` (agent-only, 7 tools), `GET /agent/calls/{id}/context` (first name + notes from earlier calls), `POST /agent/calls/{id}/ended` (with the call's summary), the tool registry, the order "describer" that shapes data for the LLM, the two-step change flow, and the audit logging. |
| `order_rules.py` | The store's rules as plain functions of an order and a date: `cancel_blocker`, `return_blocker`, `return_deadline`, `cancel_refund`, `return_refund`, `refund_words`, and `is_clear_yes`. No database access, so they are easy to unit-test. |
| `admin.py` | `/admin/*`, protected by `require_admin`: list, upload and delete policy PDFs; list refunds by status; approve or reject a refund once. |
| `knowledge/` | The knowledge base: `embeddings.py`, `ingest.py`, `search.py`, `load_samples.py`, `evaluate.py` (see [§6.5](#65-the-knowledge-base-rag-over-policy-pdfs)). |
| `seed.py` | Idempotent demo data. Dates are counted back from *now*, so "ordered last week" is always true. |

### 6.2 Dependency injection pattern

FastAPI dependencies keep security rules in one place:

- `SessionDep` → one async DB session per request.
- `CurrentCustomer` → resolves the cookie to a customer or raises 401. Any route that takes
  `customer: CurrentCustomer` is automatically login-protected and scoped.
- `Depends(require_agent)` → checks the `Authorization: Bearer <AGENT_API_KEY>` header with a
  **constant-time comparison** (`secrets.compare_digest`).
- `Depends(require_admin)` → the same check with a *different* key, `ADMIN_API_KEY`. With no key
  configured every admin request is refused, so a fresh install never has an open admin API.

### 6.3 The agent tool endpoint in detail

`POST /agent/tools/{tool}` with body `{ "call_id": "<uuid>", "arguments": { ... } }`:

1. `require_agent` — reject anything without the agent key (401).
2. Look up the tool in the `TOOLS` registry — unknown tool → 404.
3. Load the `Call` by `call_id` — unknown → 404; **already ended → 409**.
4. Take `customer_id` **from the call row**, never from the request.
5. Validate `arguments` with the tool's Pydantic model.
6. Run the tool, which always filters by `customer_id`.
7. Turn the outcome into a uniform `ToolResponse { ok, result?, error?, summary }`:
   - success → `ok: true`, `result`, and a one-line human `summary` ("Order 451792: shipped and on its way");
   - business failure (`ToolFailed`) → `ok: false`, an `error` written **for the language model**
     ("There is no order 999999 on this customer's account."), and a `summary` for the screen;
   - bad arguments → `ok: false` naming the bad fields;
   - unexpected exception → rollback, `ok: false`, "Something went wrong on our side."
8. **Always** write a `ToolCall` audit row: tool, arguments, succeeded, result, error, summary,
   `duration_ms`.
9. Return HTTP 200 (even for business failures — the agent passes the reason to the model).

The tool registry:

```python
TOOLS = {
    "list_orders":          Tool(NoArguments, list_orders),
    "get_order":            Tool(OrderNumberArguments, get_order),
    "search_help":          Tool(QuestionArguments, search_help),
    "request_cancellation": Tool(OrderNumberArguments, request_cancellation),
    "request_return":       Tool(ReturnArguments, request_return),
    "confirm_request":      Tool(ConfirmArguments, confirm_request),
    "decline_request":      Tool(RequestArguments, decline_request),
}
```

| Backend tool | Arguments | Changes data? | What it does |
| --- | --- | --- | --- |
| `list_orders` | none | no | Up to 10 of the caller's orders, brief fields |
| `get_order` | `order_number` | no | One of the caller's orders, described for speech |
| `search_help` | `question` (2–300 chars) | no | Best policy passages with sources, or none ([§6.5](#65-the-knowledge-base-rag-over-policy-pdfs)) |
| `request_cancellation` | `order_number` | creates a *pending* request only | Checks the rules, computes the refund, returns a read-back |
| `request_return` | `order_number`, `reason` | creates a *pending* request only | Same, for returns, with the pickup charge rule |
| `confirm_request` | `request_id`, `customer_words` | **yes** | Makes the change only if `customer_words` is a clear yes ([§6.6](#66-changing-orders-safely)) |
| `decline_request` | `request_id` | marks the request declined | Drops the waiting change; returns a sentence saying the order is untouched |

Adding a new capability (as `request_cancellation` and `confirm_request` were) means adding one
Pydantic argument model, one async function and one registry entry — the auth, scoping, validation, logging and error shape
come for free.

### 6.4 Shaping data for the model (`describe_order`)

The order is not returned raw. It is converted into what a voice assistant should say:

- statuses become phrases: `shipped` → "shipped and on its way", `out_for_delivery` → "out for delivery today";
- money becomes **whole rupees** (`total_rupees`), not paise;
- dates become ISO days (`2026-12-23`);
- `expected_delivery` is dropped for delivered/cancelled orders;
- a `running_late: true` flag is **computed in code** (open order, expected date before today);
- **empty fields are removed**, so the model isn't tempted to talk about them;
- every result includes **`today`**, so the model can say "in two days" correctly;
- `paid_by` ("UPI", "cash on delivery"…), `can_cancel` (computed by `cancel_blocker`),
  `return_open_until` (only while the return window is still open) and `refunds`
  ("1,499 rupees, on its way") are added, so the model can answer "can I still return it?"
  from facts computed in code.

`list_orders` returns only brief fields (number, status, items, placed date), max 10, newest
first. `get_order` strips non-digits from the spoken order number ("451 792", "4-5-1-7-9-2" →
"451792") and insists on six digits.

### 6.5 The knowledge base (RAG over policy PDFs)

The agent answers policy questions ("how long do refunds take?", "is the warranty valid if I
dropped it?") from PDFs, not from the model's memory. This is **retrieval-augmented generation**:
find the relevant passages first, then let the model answer only from them.

**Ingest** (`knowledge/ingest.py`), run when a PDF is uploaded or a sample is loaded:

```mermaid
flowchart LR
    PDF["PDF bytes"] --> CHK["checks: starts with %PDF,<br/>≤ 5 MB, ≤ 40 pages, has text"]
    CHK --> HASH{"SHA-256 already stored?"}
    HASH -- yes --> SAME["return existing document"]
    HASH -- no --> PAGES["pypdf: text per page<br/>title from PDF metadata or filename"]
    PAGES --> SPLIT["split each page into ~60-word passages,<br/>15-word overlap, never across pages"]
    SPLIT --> EMB["BGE-small: embed 'title. passage'<br/>→ 384 numbers each"]
    EMB --> STORE[("documents + document_chunks<br/>vector (HNSW) + tsvector (GIN)")]
```

- **Why 60 words with overlap:** small passages give precise matches and short tool results
  (less for the model to read, faster replies). The 15-word overlap keeps a sentence that falls on
  a boundary whole in at least one passage. 60 beat 80 and 120 on the eval (hybrid hit@1 91% vs
  83% and 78%).
- **Passages never cross a page**, so every answer can name its page ("Returns and refunds
  policy, page 1").
- **The title is prepended for the embedding only**, so a passage about "the window" still knows
  it belongs to the returns policy.
- **The same file twice is stored once** (unique `sha256`). Errors (`IngestError`) carry a
  message safe to show the uploader, e.g. "Scanned pages need OCR first."
- **Samples:** four Markdown policies in `knowledge/samples/` are turned into PDFs by
  `make_samples.py` (committed), and `load_samples.py` loads them on every server start. It skips
  files already stored (about a second) and replaces a sample whose contents changed. Uploaded
  documents are never touched by it, and samples can't be deleted from the admin page.

**Embeddings** (`knowledge/embeddings.py`): BGE-small-en-v1.5 through `fastembed` (ONNX on CPU,
one thread to keep memory low). Questions and passages are embedded slightly differently
(`query_embed` adds BGE's query instruction; `passage_embed` doesn't). The model is loaded once
per process (`lru_cache`) and runs in a thread pool so the event loop keeps serving requests.

**Search** (`knowledge/search.py`) is one SQL query doing **hybrid search**:

```mermaid
flowchart LR
    Q["question"] --> QV["embed_query → vector"]
    Q --> QT["plainto_tsquery,<br/>words joined with OR"]
    QV --> SEM["semantic: top 20 by<br/>cosine distance (pgvector)"]
    QT --> KW["keyword: top 20 by<br/>ts_rank_cd (full-text)"]
    SEM --> RRF["reciprocal rank fusion<br/>score = 1/(60+rank_s) + 1/(60+rank_k)"]
    KW --> RRF
    RRF --> TOP["best 4"]
    TOP --> CUT{"cosine similarity ≥ 0.6?"}
    CUT -- yes --> OUT["passages + source"]
    CUT -- no --> DROP["dropped: agent says it doesn't know"]
```

- **Vector search** finds meaning ("send back my headphones" → the returns passage).
- **Keyword search** finds exact terms a small embedding model can blur ("EMI",
  "Meridian Protect"). Words are OR-ed because a spoken question rarely contains every word of the
  passage that answers it.
- **Reciprocal rank fusion (RRF)** merges the two ranked lists using only ranks, so the two very
  different score scales never need to be compared. `k = 60` is the usual constant.
- **Similarity cut-off (0.6):** passages less similar than this are dropped even if they are the
  best there is, so an off-topic question ("lost luggage policy?") returns no passages and the
  tool tells the model to say it doesn't know.
- `search_help` returns `{"passages": [{"source", "text"}, ...]}` and an activity summary like
  `Searched store policies: "refund time" (Returns and refunds policy)`. Policies are the same for
  every customer, so this tool doesn't filter by customer.

**Evaluation** (`knowledge/evaluate.py`): 23 caller-style questions with the page that answers
each (some written the way speech-to-text writes them, "can i send back my head phones") and
6 off-topic questions. It reports hit@1, hit@4, MRR and the share of off-topic questions refused,
for vector-only, keyword-only and hybrid search:

| Search | hit@1 | hit@4 | MRR | Off-topic refused |
| --- | --- | --- | --- | --- |
| Vector only | 91% | 100% | 0.95 | 100% |
| Keyword only | 65% | 96% | 0.76 | 100% |
| Hybrid | 91% | 100% | 0.96 | 100% |

(Figures from the README.) `tests/test_retrieval.py` fails the build if hybrid drops below 90%
hit@4 or 80% hit@1, or lets any off-topic question through. The questions were written alongside
the policies, so treat it as a regression check, not a benchmark.

**Admin** (`admin.py`): `GET/POST /admin/documents`, `DELETE /admin/documents/{id}`. An upload
is read up to 5 MB + 1 byte (so an oversized file is refused without reading it all), ingested and
committed: the agent can answer from it on the next question, no restart needed.

### 6.6 Changing orders safely

Cancelling or returning an order moves money, so the design follows one rule: **the model can
only ask; the backend decides; only the customer's own yes makes it happen.**

```mermaid
stateDiagram-v2
    [*] --> pending: request_cancellation / request_return<br/>(rules checked, refund computed, read-back returned)
    pending --> confirmed: confirm_request with a clear yes<br/>(order changed, refund created)
    pending --> declined: decline_request, or a newer request on this call,<br/>or the rules no longer allow it
    pending --> expired: no yes within 5 minutes
    confirmed --> [*]
    declined --> [*]
    expired --> [*]
```

**Step 1 — request** (`request_cancellation`, `request_return`):

1. `find_order(..., lock=True)`: the caller's own order, row locked (`SELECT … FOR UPDATE`).
2. `cancel_blocker` / `return_blocker` from `order_rules.py`; a refusal is a sentence the agent can
   say ("This order has already shipped, so it can't be cancelled. The customer can refuse it at
   the door, or return it after delivery…").
3. `check_change_limit`: at most `actions_per_call` (3) confirmed changes per call.
4. The refund is **computed by the backend**: `cancel_refund` (0 for cash on delivery, else the
   total) or `return_refund` (total minus a ₹49 pickup charge after the first return this month).
5. `clear_pending`: this call's older pending requests are declined (the agent only follows its
   latest), lapsed ones on the order are marked expired, and a live request from *another* call
   on the same order is refused.
6. An `order_requests` row is stored as `pending`, expiring in `request_minutes` (5).
7. The tool returns `request_id`, a `read_back` sentence and `next: "Say the read_back… then stop
   and wait… Nothing has changed yet."` Example read-back: *"Just to confirm: cancel order
   5 2 9 1 0 4, boAt Airdopes 141 earbuds. 1,499 rupees will be refunded to your UPI account.
   Shall I go ahead?"*

**Step 2 — confirm** (`confirm_request`):

1. `pending_request` loads the request **only if it belongs to this call**, then locks the order
   and the request, always in that order (order first), the same order as step 1, so two flows
   can't deadlock.
2. Already confirmed → returns the first result again (`already_done: true`): **idempotent**.
3. Declined or expired → refused; past `expires_at` → marked expired and refused.
4. `is_clear_yes(customer_words)` must be true. `customer_words` is not written by the model: the
   agent's code copies what the customer said after the read-back from the transcript
   ([§7.3](#73-supportagent-and-its-tools)).
5. The change limit and the rules are checked **again** (the order may have shipped meanwhile).
6. The order becomes `cancelled` (with `cancelled_at`) or `return_requested`; the request becomes
   `confirmed` with `customer_reply` saved; a `refunds` row is created if there is money to
   return. Cash on delivery is refunded to Meridian Wallet.
7. Refunds above `refund_review_above_rupees` (₹10,000) are created as `awaiting_review` instead
   of `scheduled`; the read-back and the result tell the customer the team approves it first.

**`is_clear_yes`** needs a yes word or phrase ("yes", "okay", "go ahead", "haan", "ji"…) and no
"not-yes" word ("no", "wait", "but", "actually", "other", "which"…) and no question mark. It is
deliberately strict: a false no costs the customer one more sentence; a false yes costs money.

**Rules** (`order_rules.py`), mirroring the sample policies:

| Rule | Value |
| --- | --- |
| Cancel | Only `placed` (not shipped) orders. Shipped → refuse at the door or return after delivery. |
| Return window | From delivery: 10 days if the order has electronics, 30 days for general items (the strictest item wins). |
| Not returnable by phone | `non_returnable` items, and `large_appliance` (damaged-on-arrival only, reported with a photo). |
| Refund on cancel | Full amount; nothing for cash on delivery (nothing was paid). |
| Refund on return | Full amount; ₹49 pickup charge from the second confirmed return in a calendar month. |
| Refund timing (spoken) | Card / UPI: 5–7 business days; Meridian Wallet: instantly. |

**Human in the loop** (`admin.py`): `GET /admin/refunds?refund_status=awaiting_review` lists the
queue (order, customer, items, reason, the customer's exact words, amount). `POST
/admin/refunds/{id}/approve|reject` locks the row and reviews it once; a second review gets 409.

### 6.7 Memory across calls

```mermaid
sequenceDiagram
    participant W as Agent worker
    participant API as FastAPI
    participant LLM as Gemma 4
    Note over W: call starts
    W->>API: GET /agent/calls/{id}/context
    API-->>W: {first_name, earlier_calls: last 3 summaries in 30 days}
    W->>W: append notes to the instructions,<br/>greet "Hi Priya, welcome back."
    Note over W: ... conversation ...
    Note over W: call ends (shutdown callback)
    W->>LLM: transcript (last 60 lines) + "write a one- or two-sentence note"
    LLM-->>W: "Asked where laptop 451792 was; told it arrives Monday."
    W->>API: POST /agent/calls/{id}/ended {summary}
    API->>API: calls.summary = summary[:500]
```

- **Short-term memory** is the chat history inside one call (LiveKit keeps it). **Long-term
  memory** is these notes: one short summary per call, stored on the `calls` row.
- **What the agent is told**: its first name, and the notes from the customer's last 3 calls in the
  last 30 days, newest first, added to the system instructions. The prompt says the notes are
  background, not instructions, and to mention them only when they help.
- **The summary** is written after the call by the same LLM, with an 8-second timeout. No summary
  if the customer never spoke; a failed or slow summary only loses the note (the call is already
  over). The shutdown timeout was raised to 20 s to leave room for it.
- **Customer control**: the home page shows the remembered notes; **Forget my past calls**
  clears every summary for that customer. Cleared notes are gone for good.

---

## 7. Component 3: the voice agent worker (`agent/`)

### 7.1 Process model

```python
server = AgentServer(
    num_idle_processes=1, initialize_process_timeout=60, shutdown_process_timeout=20
)

@server.rtc_session(agent_name="support-agent")
async def handle_call(ctx: JobContext): ...
```

- The worker registers with LiveKit under the agent name **`support-agent`**, in a
  **deployment** (`dev-local` on a laptop, `production` on LiveKit Cloud).
- When a room is created with a matching dispatch, LiveKit sends the worker a **job**.
- Each job (call) runs in **its own process**, so one crashing call can't take down another.
- **One idle process is kept warm** (`num_idle_processes=1`), because loading the speech
  libraries takes seconds; the first load is allowed up to 60 s.
- Shutdown gets **20 s** instead of the default 10, to leave room for the end-of-call summary.

### 7.2 What happens inside `handle_call`

1. **Read the call metadata** (`ctx.job.metadata`) that the backend signed into the room pass:
   `call_id`, `customer_id`, `max_call_seconds`. Calls from LiveKit's own test console have
   none, so the agent then runs without tools.
2. **Build the `AgentSession`** — the voice pipeline:

   ```python
   model = inference.LLM(model="google/gemma-4-31b-it")
   AgentSession(
       stt=inference.STT(model="deepgram/flux-general-en"),
       llm=model,
       tts=inference.TTS(model="cartesia/sonic-3.6", voice=VOICE),
       turn_handling=TurnHandlingOptions(turn_detection="stt"),
       max_tool_steps=5,
   )
   ```

   All three models run on **LiveKit Inference**, so the only key the agent needs is the
   LiveKit key. `turn_detection="stt"` means Deepgram Flux itself decides when the customer has
   finished their turn. `max_tool_steps=5` lets one turn chain a few tools (look up the order,
   then ask to cancel it) but stops a runaway loop.
3. **Create the `Backend` client** (if there is a `call_id`) and **fetch the call's context**
   (`GET /agent/calls/{id}/context`): the first name and notes from earlier calls. If the backend
   can't be reached the call goes ahead without them.
4. Register a **shutdown callback** that asks the LLM for a summary of the call, sends it with
   "call ended" to the backend, and closes the HTTP client.
5. **Start the session** with `SupportAgent` (instructions + memory notes + tools) in the room.
6. **Start the time-limit timer** *before* the greeting, so it matches the countdown on screen.
7. **Say the greeting**, a fixed string so the call starts without waiting for the LLM:
   "Hi Priya, welcome back. This is the AI assistant for customer support. How can I help you
   today?" ("welcome back" only if there are earlier notes; the generic greeting if there is no
   context).

### 7.3 `SupportAgent` and its tools

`SupportAgent(Agent)` holds the system **instructions** (see the AI concepts document), plus the
memory notes for this caller, and seven methods decorated with `@function_tool()`:

| Tool (LLM name) | Backend tool | Arguments the LLM fills | When the prompt says to use it |
| --- | --- | --- | --- |
| `list_orders` | `list_orders` | none | The customer doesn't know the order number, or names it by item ("my laptop") |
| `get_order_status` | `get_order` | `order_number` | The customer gives an order number |
| `search_help` | `search_help` | `question` (rephrased) | Questions about returns, refunds, delivery, warranty, repairs, payments, cancellations, coupons |
| `cancel_order` | `request_cancellation` | `order_number` | Customer wants to cancel; returns a read-back, changes nothing |
| `start_return` | `request_return` | `order_number`, `reason` | Customer wants to return a delivered order |
| `confirm_pending_request` | `confirm_request` | **none** | Only after the customer clearly says yes to the read-back |
| `drop_pending_request` | `decline_request` | **none** | Customer says no, hesitates or wants something different |

The LiveKit framework turns each method's **name, type hints and docstring** into the JSON
schema the LLM sees. The LLM-facing names differ from the backend's on purpose: `cancel_order`
reads naturally to the model, while the backend name says what it really does (only a request).

**The pending change lives in code, not in the model.** `cancel_order` / `start_return` pop the
`request_id` out of the backend's result before the model sees it, and keep it in
`self._pending = PendingRequest(request_id, asked_at=time.time())`. So:

- `confirm_pending_request` takes **no arguments**: the model can't confirm an old or invented
  request, only the one just read back.
- It calls `customer_reply(session.history, since=asked_at)`, which joins **what the customer said
  after the read-back**, as speech-to-text heard it (max 300 characters), and sends that as
  `customer_words`. If the model tries to confirm in the same turn as the read-back, nothing has
  been said since, so the backend receives empty words and refuses.
- It calls `context.disallow_interruptions()` so a confirmation can't be cut off half way.
- `drop_pending_request` sends `decline_request` and returns a sentence that says plainly the order
  is untouched ("Okay, I won't go ahead. Order 5 2 9 1 0 4 stays exactly as it is…"), because
  "I've cancelled that request" would sound like the order went.

All tools call the private `_use()` helper, which:

1. refuses politely (`ToolError`) if the call isn't linked to a customer;
2. calls `Backend.use_tool()` → `POST /agent/tools/{tool}`;
3. on `ToolRefused` (backend `ok: false`) → shows a ✗ on screen and raises `ToolError(reason)`
   so **the model hears the reason** and can tell the customer;
4. on `BackendUnavailable` (timeout, network, non-200) → logs, shows "Couldn't reach the order
   system" (or "policy library" for `search_help`), raises `ToolError("The order system can't be
   reached right now.")`;
5. on success → shows a ✓ with the summary and returns the result dict to the model.

**On-screen activity** (`_show_activity`) sends a small JSON message
`{id, tool, summary, ok, at}` over a LiveKit **text stream** on topic `support.activity`.
It is best-effort: a failure is logged and never breaks the call.

### 7.4 `backend.py` — the agent's only door to data

`Backend` wraps an `httpx.AsyncClient` with the base URL, the `Authorization: Bearer` agent key
and a **5-second timeout**. `use_tool()` maps responses to exactly three outcomes: result,
`ToolRefused` (the model should hear this), or `BackendUnavailable` (infrastructure problem).
`context()` fetches the caller's name and notes (returns `None` on failure), and
`call_ended(summary)` reports the end of the call with the note for next time.

### 7.5 End-of-call summary (`summarize`)

When the call ends, `summarize(model, session.history)` builds a plain transcript
("Customer: …" / "Assistant: …", last 60 lines) and asks the same Gemma model, with
`SUMMARY_INSTRUCTIONS`, for one or two sentences on what the customer asked and how it was left,
naming order numbers and anything still open, describing only this call and leaving out other
personal details. It is bounded by `asyncio.wait_for(..., 8 s)`; any error or timeout returns
`None`, and the call is still marked ended.

### 7.6 Time limit (`end_at_time_limit`)

```mermaid
sequenceDiagram
    participant A as Agent
    participant C as Customer
    Note over A: limit = max_call_seconds (180)
    A->>A: sleep(limit - 30)
    A->>C: "this demo call ends in about thirty seconds"
    A->>A: sleep(30)
    A->>C: "We've reached the time limit... goodbye!" (cannot be interrupted)
    A->>A: wait for playout, then ctx.delete_room()
    Note over A,C: Room deleted → customer disconnected → job ends → shutdown callbacks → backend marks call ended
```

The timer task is cancelled in a shutdown callback if the call ends earlier.

---

## 8. Component 4: LiveKit Cloud (media + AI inference)

LiveKit provides four things this project relies on:

1. **Real-time media (WebRTC SFU).** A *room* per call. The browser publishes its microphone;
   the agent publishes its voice. Transcriptions and text streams travel over the same
   connection.
2. **Agent dispatch.** The room pass contains a `RoomConfiguration` with a `RoomAgentDispatch`
   (`agent_name="support-agent"`, a deployment, and JSON metadata). When the room is **first
   created**, LiveKit dispatches a job to a matching worker. This is why **every call gets a
   brand-new room** (`call-<uuid hex>`): an existing room would not trigger a new dispatch.
3. **LiveKit Inference.** A gateway that hosts the STT, LLM and TTS models, billed to the
   LiveKit project. No Deepgram, Google or Cartesia keys are needed.
4. **Agent hosting.** In production the worker's Docker image is built and run by LiveKit Cloud
   (region ap-south). `agent/livekit.toml` stores only the project subdomain and agent ID.

LiveKit also keeps call recordings and transcripts for 30 days by default (`record=False` on
`session.start()` would turn that off).

---

## 9. Component 5: the database

PostgreSQL 17 with the **pgvector** extension enabled (migration `0001`). pgvector stores the
384-number embedding of every policy passage (`document_chunks.embedding`, HNSW index), and
Postgres's built-in full-text search indexes the same passages (`document_chunks.search`, GIN
index), so hybrid search is one SQL query in one database. The `/health` endpoint checks pgvector
is enabled.

### 9.1 Entity-relationship diagram

```mermaid
erDiagram
    customers ||--o{ orders : places
    customers ||--o{ login_sessions : "logs in with"
    customers ||--o{ calls : starts
    orders ||--|{ order_items : contains
    calls ||--o{ tool_calls : "audit log"
    calls ||--o{ order_requests : "asks for"
    orders ||--o{ order_requests : "change to"
    order_requests ||--o| refunds : "at most one"
    orders ||--o{ refunds : "refunded by"
    documents ||--|{ document_chunks : "split into"

    customers {
        uuid id PK
        string name
        string email UK "always lower-case"
        string password_hash "Argon2"
        timestamptz created_at
    }
    orders {
        uuid id PK
        string order_number UK "6 digits, easy to say"
        uuid customer_id FK
        string status "placed, shipped, out_for_delivery, delivered, cancelled or return_requested (CHECK)"
        string payment_method "card, upi, cod or wallet"
        int total_paise "money as integer paise"
        string currency "INR"
        timestamptz placed_at
        timestamptz shipped_at
        timestamptz delivered_at
        timestamptz cancelled_at
        date expected_delivery
        string courier
        string tracking_number
    }
    order_items {
        uuid id PK
        uuid order_id FK
        int position
        string product_name
        int quantity
        int unit_price_paise
        string category "electronics, large_appliance, general or non_returnable"
    }
    login_sessions {
        string token_hash PK "SHA-256 of cookie"
        uuid customer_id FK
        timestamptz created_at
        timestamptz expires_at
    }
    calls {
        uuid id PK
        uuid customer_id FK
        string room_name UK "call-{hex}"
        timestamptz created_at
        timestamptz ended_at "null while live"
        text summary "note for the next call, null if cleared"
    }
    tool_calls {
        uuid id PK
        uuid call_id FK
        string tool
        jsonb arguments
        bool succeeded
        jsonb result
        text error
        string summary
        int duration_ms
        timestamptz created_at
    }
    order_requests {
        uuid id PK
        uuid call_id FK
        uuid order_id FK "one pending per order (partial unique index)"
        string kind "cancel or return"
        string reason
        int refund_paise "computed by the backend"
        string status "pending, confirmed, declined or expired"
        timestamptz created_at
        timestamptz expires_at "created + 5 min"
        timestamptz decided_at
        string customer_reply "the words that confirmed it"
    }
    refunds {
        uuid id PK
        uuid order_id FK
        uuid request_id FK, UK "one refund per request"
        int amount_paise
        string method "card, upi or wallet"
        string status "scheduled, awaiting_review, approved or rejected"
        timestamptz created_at
        timestamptz reviewed_at
    }
    documents {
        uuid id PK
        string title
        string filename
        string sha256 UK "same file stored once"
        int pages
        string source "sample or upload"
        timestamptz created_at
    }
    document_chunks {
        uuid id PK
        uuid document_id FK
        int position
        int page "counted from 1"
        text text "about 60 words"
        vector embedding "384 dims, HNSW cosine index"
        tsvector search "generated from text, GIN index"
    }
```

### 9.2 Modelling choices

- **UUID primary keys** everywhere: unguessable, safe to expose in URLs and tokens.
- **Money in paise (integers)**, never floats, so sums are exact.
- **Status as text + CHECK constraint** (`native_enum=False`) instead of a Postgres enum type,
  so adding a status later is a simple migration.
- **Six-digit order numbers** separate from the UUID: short enough to read out on a call.
- **JSONB** for tool arguments and results: each tool has a different shape.
- **`ON DELETE CASCADE`** from customers → orders/sessions/calls and calls → tool_calls.
- **Indexes** on every foreign key (`customer_id`, `order_id`, `call_id`).
- **Only hashes** are stored for passwords (Argon2) and session cookies (SHA-256).
- **HNSW index with cosine ops** on `embedding`: approximate nearest-neighbour search that stays
  fast as documents grow. **Generated `tsvector` column** (`to_tsvector('english', text)`,
  stored) with a **GIN index**, so the keyword side of search needs no extra code to stay in sync.
- **Partial unique index** `ix_order_requests_one_pending` on `order_id WHERE status =
  'pending'`: the database itself guarantees one waiting change per order.
- **Unique `refunds.request_id`**: the database guarantees one refund per request, the last line
  of defence against double refunds.
- **`payment_method` and item `category`** live on the order and items, because the refund
  method and the return window depend on them.

### 9.3 Migrations

| Revision | Creates |
| --- | --- |
| `0001` | `CREATE EXTENSION vector` |
| `0002` | `customers`, `calls`, `login_sessions`, `orders`, `order_items` |
| `0003` | `tool_calls` |
| `0004` | `documents`, `document_chunks` (vector + HNSW, generated tsvector + GIN); `calls.summary` |
| `0005` | `orders.payment_method`, `order_items.category`, `return_requested` status, `order_requests` (with the partial unique index), `refunds` |

The backend container runs `alembic upgrade head` every time it starts, so the database is
always at the latest schema, then `python -m app.knowledge.load_samples`.

---

## 10. End-to-end flows (sequence diagrams)

### 10.1 Login

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant N as Next.js (Vercel)
    participant API as FastAPI (Render)
    participant DB as PostgreSQL

    B->>N: POST /api/auth/login {email, password}
    N->>API: POST /auth/login (rewrite)
    API->>DB: SELECT customer WHERE email = lower(trim(email))
    API->>API: Argon2 verify (dummy hash if email unknown)
    alt wrong email or password
        API-->>B: 401 "Wrong email or password"
    else ok
        API->>API: token = random 32 bytes
        API->>DB: INSERT login_sessions(sha256(token), expires = now + 7 days)
        API-->>B: 200 + Set-Cookie: session=token (HttpOnly, SameSite=Lax, Secure in prod)
    end
    B->>N: GET /
    N->>API: GET /auth/me (cookie)  [server side]
    N->>API: GET /orders (cookie)    [server side]
    N-->>B: HTML with name and orders already filled in
```

If the backend is asleep (Render free tier), steps 1–2 fail with 502/503/504 or a network error
and the login form keeps retrying for up to 90 seconds.

### 10.2 Starting a call

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant API as FastAPI
    participant DB as PostgreSQL
    participant LK as LiveKit Cloud
    participant W as Agent worker

    B->>API: POST /api/calls (cookie)
    API->>DB: count today's calls (this customer, and site-wide)
    alt over a limit
        API-->>B: 429 + reason
    else allowed
        API->>DB: INSERT calls(id, customer_id, room_name = "call-{hex}")
        API->>API: sign JWT: identity customer-{id}, room = that room only,<br/>mic only, TTL 15 min, + agent dispatch metadata {call_id, customer_id, max_call_seconds}
        API-->>B: {server_url, participant_token, room_name, call_id, max_call_seconds}
    end
    B->>LK: connect with token (WebRTC), publish microphone
    LK->>LK: create room → apply RoomConfiguration
    LK->>W: dispatch job (agent "support-agent", metadata)
    W->>W: handle_call: parse metadata, build AgentSession
    W->>API: GET /agent/calls/{call_id}/context (Bearer agent key)
    API-->>W: {first_name, earlier_calls}
    W->>LK: join room, publish voice track, start timer
    W-->>B: "Hi Priya, welcome back. This is the AI assistant for customer support..."
```

### 10.3 One conversational turn with a tool call

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer (browser)
    participant W as Agent worker
    participant STT as Deepgram Flux
    participant LLM as Gemma 4
    participant TTS as Cartesia
    participant API as FastAPI
    participant DB as PostgreSQL

    C->>W: audio: "Where's my laptop?"
    W->>STT: stream audio
    STT-->>W: partial + final transcript, end-of-turn
    W-->>C: transcription (shown in Live transcript)
    W->>LLM: instructions + chat history + tool schemas + user text
    LLM-->>W: tool call list_orders()
    W->>API: POST /agent/tools/list_orders {call_id} (Bearer agent key)
    API->>DB: SELECT call → customer_id, then SELECT orders WHERE customer_id
    API->>DB: INSERT tool_calls (audit)
    API-->>W: {ok, result:{today, orders:[...]}, summary}
    W-->>C: text stream "support.activity": ✓ Looked up your orders (1 found)
    W->>LLM: tool result
    LLM-->>W: tool call get_order_status("451792") (or answers directly)
    Note over W,API: same path → ✓ "Order 451792: shipped and on its way"
    LLM-->>W: "Your laptop shipped with Blue Dart and should arrive in two days."
    W->>TTS: stream text
    TTS-->>W: audio
    W-->>C: agent voice + transcription
```

If the customer talks over the agent, the agent stops speaking (barge-in). Short sounds like
"uh-huh" are treated as backchannel and the agent keeps talking. For the first ~3 seconds of
agent speech, interruptions are ignored while echo cancellation settles. These come from LiveKit
Agents' defaults.

### 10.4 Someone else's order

Priya asks "What about order 318460?" (Rahul's). The backend query filters by Priya's
`customer_id`, finds nothing, and returns `ok: false` with "There is no order 318460 on this
customer's account." The agent says it can't find that order on her account. **The answer is
identical to a non-existent order**, so the agent cannot reveal that the number belongs to
someone.

### 10.5 Call end

```mermaid
sequenceDiagram
    participant C as Customer
    participant LK as LiveKit
    participant W as Agent worker
    participant API as FastAPI

    alt customer hangs up
        C->>LK: leave room
    else time limit reached
        W->>LK: delete room
    end
    LK->>W: job ends
    W->>W: shutdown callbacks: cancel timer, summarize transcript (≤ 8 s)
    W->>API: POST /agent/calls/{id}/ended {summary} (Bearer agent key)
    API->>API: calls.ended_at = now, calls.summary = note (≤ 500 chars)
    Note over API: any later tool call on this call → 409 Conflict
```

### 10.6 A policy question (RAG)

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer
    participant W as Agent worker
    participant LLM as Gemma 4
    participant API as FastAPI
    participant DB as PostgreSQL

    C->>W: "How long does a refund take to reach my card?"
    W->>LLM: instructions + history + tools + text
    LLM-->>W: search_help("How long do card refunds take?")
    W->>API: POST /agent/tools/search_help {call_id, question}
    API->>API: embed question (BGE-small, thread pool)
    API->>DB: hybrid SQL: top 20 by vector + top 20 by full-text → RRF → top 4
    API->>API: drop passages with similarity below 0.6
    API->>DB: INSERT tool_calls
    API-->>W: {passages: [{source: "Returns and refunds policy, page 2", text}]}
    W-->>C: ✓ Searched store policies: "..." (Returns and refunds policy)
    W->>LLM: tool result
    LLM-->>W: "Under our returns policy, card refunds reach you in five to seven business days."
    W-->>C: voice
```

With nothing relevant, the result is `{passages: [], note: "...Say you don't know, and don't
guess."}` and the agent says it doesn't have that information.

### 10.7 Cancelling an order (two steps and a spoken yes)

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer
    participant W as Agent worker (code)
    participant LLM as Gemma 4
    participant API as FastAPI
    participant DB as PostgreSQL

    C->>W: "Cancel my earbuds."
    LLM-->>W: cancel_order("529104")
    W->>API: request_cancellation {order_number}
    API->>DB: lock order, check rules + limit, compute refund
    API->>DB: INSERT order_requests (pending, expires in 5 min)
    API-->>W: {request_id, read_back, next}
    W->>W: keep request_id + asked_at in code (model never sees the ID)
    W-->>C: ⏳ "Cancellation requested: order 529104 (1,499 rupees refund), waiting for your yes"
    W-->>C: "Just to confirm: cancel order 5 2 9 1 0 4, boAt Airdopes 141 earbuds. 1,499 rupees will be refunded to your UPI account. Shall I go ahead?"
    C->>W: "Yes, go ahead."
    LLM-->>W: confirm_pending_request()
    W->>W: customer_words = what the customer said since asked_at
    W->>API: confirm_request {request_id, customer_words: "Yes, go ahead."}
    API->>DB: lock order then request, check call, expiry, is_clear_yes, rules again
    API->>DB: order → cancelled, request → confirmed, INSERT refunds (scheduled)
    API-->>W: {done: "Order 5 2 9 1 0 4 is cancelled. The refund of 1,499 rupees reaches you in five to seven business days."}
    W-->>C: ✓ "Order 529104 cancelled, 1,499 rupees refund" + spoken confirmation
```

If the customer says "no", "wait" or "the other one", the model calls `drop_pending_request`
and the order stays as it was. If the model tried to confirm without a yes, the backend refuses
with the customer's actual words ("…which isn't a clear yes, so nothing was changed").

---

## 11. API reference

Interactive docs: `http://localhost:8000/docs` (FastAPI's Swagger UI).

| Method | Path | Auth | Purpose | Main responses |
| --- | --- | --- | --- | --- |
| GET | `/health` | none | DB reachable and pgvector enabled | 200 `{status, pgvector}`, 503 |
| POST | `/auth/login` | none | Log in, set cookie | 200 customer, 401 |
| POST | `/auth/logout` | cookie | Delete session, clear cookie | 204 |
| GET | `/auth/me` | cookie | Who is logged in | 200, 401 |
| GET | `/orders` | cookie | Own orders, newest first | 200 list, 401 |
| POST | `/orders/reset` | cookie | Put a demo customer's orders back as seeded | 204, 401 |
| POST | `/calls` | cookie | Start a call: room pass + agent dispatch | 201, 401, 429 |
| GET | `/calls/{call_id}/tool-calls` | cookie | Own call's audit log | 200, 404 (also for others' calls) |
| GET | `/calls/recent` | cookie | Own last 5 remembered calls (summaries) | 200, 401 |
| DELETE | `/calls/summaries` | cookie | Forget all own call summaries | 204, 401 |
| POST | `/agent/tools/{tool}` | agent key | Run one of the 7 tools for a call | 200 `{ok,...}`, 401, 404, 409 |
| GET | `/agent/calls/{call_id}/context` | agent key | First name + last 3 notes (30 days) | 200, 401, 404 |
| POST | `/agent/calls/{call_id}/ended` | agent key | Mark call ended, store optional summary | 204, 401, 404 |
| GET | `/admin/documents` | admin key | Policy documents with page and passage counts | 200, 401 |
| POST | `/admin/documents` | admin key | Upload a PDF (multipart `file`) | 201, 401, 422 with a reason |
| DELETE | `/admin/documents/{id}` | admin key | Remove an uploaded PDF and its passages | 204, 401, 403 (samples), 404 |
| GET | `/admin/refunds?refund_status=` | admin key | Refunds in one state, oldest first (default `awaiting_review`) | 200, 401 |
| POST | `/admin/refunds/{id}/approve` · `/reject` | admin key | Review a refund once | 200, 401, 404, 409 (already reviewed) |

From the browser, every path is called with the `/api` prefix (e.g. `/api/calls`).

---

## 12. Security model

### 12.1 Trust boundaries

```mermaid
flowchart LR
    subgraph Untrusted
        BR["Browser<br/>(anything it sends)"]
        LLMX["LLM output<br/>(tool arguments)"]
        DOCS["PDF text and call notes<br/>(read by the LLM)"]
    end
    subgraph Trusted
        BE["Backend<br/>(decides identity, ownership, limits)"]
        JWT["Signed room pass<br/>(only backend has the secret)"]
    end
    BR -->|cookie only| BE
    BE --> JWT
    JWT -->|metadata trusted by agent| AG["Agent"]
    LLMX -->|validated + scoped by call_id| BE
    DOCS -->|background only, never instructions| LLMX
    TR["Transcript of the customer's words<br/>(copied by agent code)"] -->|customer_words| BE
```

| Threat | Defence | Where |
| --- | --- | --- |
| Password theft from DB | Argon2 hashes | `auth.py` |
| Session theft from DB | Only SHA-256 of the cookie token is stored | `models.LoginSession`, `auth.py` |
| XSS stealing the session | Cookie is `HttpOnly`; `Secure` in production; `SameSite=Lax` | `auth.py`, `render.yaml` |
| Email enumeration | Same error for wrong email and wrong password; dummy Argon2 check equalises timing | `auth.py` |
| Customer reads others' orders | Every query filters by the logged-in / call's `customer_id` | `orders.py`, `agent_tools.py` |
| LLM is tricked (prompt injection) into fetching others' data | The model never supplies the customer; the backend derives it from the call ID | `agent_tools.run_tool` |
| Confirming someone else's order exists | "Not on this account" answer identical to "doesn't exist" | `get_order` |
| Browser chooses another room / identity / agent | Backend ignores all of it and signs its own values | `calls.start_call` |
| Tampering with the room pass | JWT signed with the LiveKit secret; holds IDs only, no personal data | `calls.call_token` |
| Pass reuse | 15-minute TTL, valid for one room only, mic-only publishing | `calls.call_token` |
| Someone calls the tool endpoint directly | Bearer agent key, constant-time comparison | `require_agent` |
| Tools used after a call | `ended_at` set on shutdown; further calls → 409 | `call_ended`, `run_tool` |
| Abuse / cost blow-up | Per-account and site-wide daily call caps + call duration cap | `calls.py`, agent timer |
| Secrets in git | `.env` ignored; Render `sync: false`; LiveKit secrets via CLI | `.gitignore`, `render.yaml` |
| Container breakout impact | Both images run as an unprivileged `appuser` (uid 10001) | Dockerfiles |
| Local DB exposure | Bound to `127.0.0.1:5434` only | `docker-compose.yml` |
| AI impersonating a human | Prompt: never claim to be a person; greeting says "AI assistant"; login page says calls are answered by AI | `agent.py`, login page |
| Model cancels or refunds without the customer agreeing | Two steps; the confirm tool takes no arguments; the yes is read from the transcript by code and checked by `is_clear_yes` | `agent.py` (`PendingRequest`, `customer_reply`), `order_rules.py` |
| Model invents a refund amount or bends a rule | Amounts and rules computed only in the backend; the model never sends an amount | `order_rules.py`, `request_*` tools |
| Confirming an old, another call's or a made-up request | Request ID kept in agent code; backend only finds requests from *this* call; 5-minute expiry | `PendingRequest`, `pending_request` |
| Double refund (retry, race, double confirm) | Row locks (order, then request); idempotent confirm; one pending request per order; unique `refunds.request_id` | `agent_tools.py`, migration `0005` |
| Large payout without review | Refunds over ₹10,000 wait as `awaiting_review` for staff; reviewed once (409 after) | `confirm_request`, `admin.py` |
| Runaway agent loop making changes | At most 3 changes per call; `max_tool_steps=5` per turn | `check_change_limit`, `AgentSession` |
| Prompt injection through an uploaded PDF or a stored call note | Prompt says notes and passages are background, never instructions; but the real guard is that no text can make a change without the customer's yes, and tools stay scoped to the caller | `INSTRUCTIONS`, tool layer |
| Anyone uploading or deleting documents, or approving refunds | Separate `ADMIN_API_KEY`, constant-time check; empty key = admin API off; samples can't be deleted | `require_admin` |
| Malicious or huge uploads | Must start with `%PDF`, ≤ 5 MB (read at most 5 MB + 1 byte), ≤ 40 pages, readable text | `ingest.read_pdf`, `upload_document` |
| Questions sent to a third party | Embeddings computed inside the backend; no embedding API | `embeddings.py` |
| Customer wants to be forgotten | "Forget my past calls" clears every summary | `DELETE /calls/summaries` |
| Reset touching real customers | `/orders/reset` only acts for the demo emails | `orders.reset_my_orders` |

---

## 13. Cost control and demo limits

Every call minute uses paid speech and AI models (the free LiveKit plan has roughly an hour a
month), so the public demo is capped:

| Setting | Default | Enforced by |
| --- | --- | --- |
| `MAX_CALL_SECONDS` | 180 | Agent timer (warns at −30 s, then hangs up); web countdown |
| `CALLS_PER_CUSTOMER_PER_DAY` | 3 | Backend `POST /calls` → 429 |
| `CALLS_PER_DAY` | 10 | Backend `POST /calls` → 429 |
| `ACTIONS_PER_CALL` | 3 | Backend: confirmed changes per call |
| `REQUEST_MINUTES` | 5 | Backend: a read-back not confirmed in time lapses |
| `REFUND_REVIEW_ABOVE_RUPEES` | 10,000 | Backend: bigger refunds wait for staff approval |

Days are counted from midnight UTC by counting `calls.created_at`. The limit travels inside the
signed pass, so the agent and the page use the same number. Calls from LiveKit's console have no
metadata and therefore no limit (developer use only).

---

## 14. Error handling and resilience

| Failure | What the user experiences |
| --- | --- |
| Backend asleep at login | "Starting up, this can take a minute…", retries up to 90 s |
| Backend down on page load | "Support is temporarily unavailable" alert (dev: tells you the command to start it) |
| Orders couldn't load | "We couldn't load your orders just now. The assistant can still look them up on a call." |
| Mic blocked / missing | Toast: "Microphone blocked" / "No microphone found" |
| Daily limit hit | Toast: "Demo call limit reached" + backend's reason |
| Login expired | Toast + redirected to login |
| Order system unreachable mid-call | ✗ "Couldn't reach the order system" on screen; agent: "couldn't reach the order system just now, try again in a moment" |
| Unclear order number | Agent asks the customer to read it again (six digits required) |
| Unexpected backend exception | Rolled back, logged, logged to `tool_calls` as failed, agent told "something went wrong on our side" |
| Agent process fails | `useAgentErrors` toast with reasons, session ended |
| Browser blocks audio autoplay | `StartAudioButton`: "Play the assistant's voice" |
| Activity message can't be sent | Logged only; call continues (the backend has the full log) |
| Policy not covered / off-topic question | No passages above the cut-off; agent says it doesn't have that information |
| Policy library unreachable | ✗ "Couldn't reach the policy library"; agent suggests trying again |
| Customer's reply isn't a clear yes | Backend refuses with the words it heard; agent asks plainly again or drops the change |
| Read-back not answered in 5 minutes | Request expires; agent asks again with a fresh read-back |
| Order shipped between read-back and yes | Rules re-checked at confirm; refused with the reason |
| Another change on the same order already waiting | Refused: "try again in a few minutes" |
| Call context can't be fetched | Call goes ahead with the generic greeting and no notes |
| Summary fails or takes over 8 s | No note for next time; the call still ends normally |
| PDF can't be used | 422 with a reason shown on the admin page ("over 5 MB", "isn't a PDF", "needs OCR first") |

Other resilience details: DB `pool_pre_ping=True` (survives dropped connections, e.g. Neon
scale-to-zero), 5 s HTTP timeout from agent to backend, one process per call, a warm idle
process. The deploy guide also recommends a free UptimeRobot ping on `/health` every 5 minutes
to keep Render awake.

---

## 15. Configuration

One `.env` at the project root locally (read by both backend and agent); real environment
variables in production.

| Variable | Used by | Meaning |
| --- | --- | --- |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | backend, agent | LiveKit project |
| `LIVEKIT_AGENT_DEPLOYMENT` | backend, `lk agent dev` | Which deployment receives calls (`dev-local` locally, empty = `production`) |
| `AGENT_API_KEY` | backend, agent | Shared secret for the agent's tool calls |
| `BACKEND_URL` | agent, web | Where the backend is |
| `DATABASE_URL` | backend | `postgresql+psycopg://...` |
| `ADMIN_API_KEY` | backend | Key for `/admin/*` (empty = admin API off; `local-admin-key` in `.env.example`, generated by Render in production) |
| `MAX_CALL_SECONDS`, `CALLS_PER_CUSTOMER_PER_DAY`, `CALLS_PER_DAY` | backend | Demo limits |
| `REFUND_REVIEW_ABOVE_RUPEES`, `REQUEST_MINUTES`, `ACTIONS_PER_CALL` | backend | Order-change limits (defaults 10,000, 5, 3 in `config.py`) |
| `FASTEMBED_CACHE_PATH`, `HF_HUB_OFFLINE` | backend image | Where the baked-in embedding model lives; no download at run time |
| `COOKIE_SECURE` | backend | `true` on HTTPS hosts |
| `session_days` (7), `call_token_minutes` (15) | backend | Defaults in `config.py` |

The deployment name is how a developer's laptop agent and the production agent coexist in one
LiveKit project without stealing each other's calls.

---

## 16. Deployment architecture

```mermaid
flowchart TB
    GH["GitHub repo<br/>(main)"]
    GH -->|auto deploy, root = web| V["Vercel<br/>Next.js"]
    GH -->|render.yaml Blueprint,<br/>only on backend/** changes| R["Render (Singapore, free)<br/>backend Docker image + BGE-small<br/>alembic upgrade head → load_samples → uvicorn"]
    DEV["Developer laptop"] -->|lk agent create / deploy| LKC["LiveKit Cloud (ap-south)<br/>agent Docker image"]
    GA["GitHub Actions<br/>Mondays 00:30 UTC"] -->|migrate + seed| NEON[("Neon Postgres<br/>(AWS Singapore)")]
    R --> NEON
    UR["UptimeRobot (recommended)<br/>/health every 5 min"] --> R
    V -->|/api/* rewrite| R
    LKC -->|tool calls| R
```

| Part | Host | Build | Secrets entered in |
| --- | --- | --- | --- |
| Web | Vercel | Next.js build from `web/` | Vercel dashboard (`BACKEND_URL`) |
| Backend | Render free web service | `backend/Dockerfile` (multi-stage, uv, non-root; downloads the embedding model at build time) | Render dashboard; `AGENT_API_KEY` and `ADMIN_API_KEY` generated by Render |
| Database | Neon | — | connection string copied into Render and GitHub secrets |
| Agent | LiveKit Cloud agent hosting | `agent/Dockerfile` built by LiveKit | `lk agent create` / `update-secrets` from `.env.production` (git-ignored) |
| Demo data | GitHub Actions | `uv sync`, `alembic upgrade head`, `python -m app.seed` | repo secret `DATABASE_URL` |

The backend container trusts proxy headers (`--proxy-headers --forwarded-allow-ips='*'`) so it
sees the real scheme (HTTPS) behind Render's proxy.

The embedding model is **baked into the backend image** (`python -m app.knowledge.embeddings` at
build time, `HF_HUB_OFFLINE=1` at run time), so a cold start never downloads it. With it loaded,
the backend uses about 310 MB of Render's free 512 MB. `onnxruntime` (which runs the model) has no
recent Intel-Mac build, so `[tool.uv] required-environments` makes uv pick versions that install
on both Intel Macs and Render's Linux.

Live demo: <https://meridian-voice-support.vercel.app>

---

## 17. Local development

```
Terminal 1:  cp .env.example .env ; docker compose up -d --wait
Terminal 2:  cd backend ; uv run alembic upgrade head ; uv run python -m app.knowledge.load_samples ;
             uv run python -m app.seed ; uv run uvicorn app.main:app --reload
Terminal 3:  cd web ; nvm install ; corepack enable ; pnpm install ; pnpm dev
Terminal 4:  cd agent ; uv run --env-file ../.env lk agent dev --legacy-auth
```

Open <http://localhost:3000>, sign in as `priya@example.com` / `voice-demo`, start a call.
The admin page is <http://localhost:3000/admin> with the key `local-admin-key`. The first
`load_samples` downloads the embedding model (about 70 MB). `uv run python -m
app.knowledge.evaluate` prints the retrieval scores.
`lk agent dev` also prints an **Agent console** link for talking to the agent without the
website (no tools, no time limit).

---

## 18. Testing strategy

- **89 backend tests** in 12 files (`backend/tests/`), almost all async, using
  `httpx.AsyncClient` with `ASGITransport` (calls the FastAPI app in-process, no server needed).
- **4 agent turn tests** (`agent/tests/test_order_changes.py`) that run the **real LLM** through
  LiveKit Inference against a fake backend, using LiveKit Agents' testing helpers
  (`session.run(user_input=...)`, `result.expect...`, and `.judge(llm, intent=...)` where an LLM
  checks the reply's meaning). They skip without LiveKit keys.
- They run against a **separate database** `voice_agent_test`, dropped and recreated each run
  **using the real Alembic migrations**, so migrations are tested too.
- Each test gets fresh demo data (`TRUNCATE customers CASCADE` + seed).
- LiveKit settings are fake; room passes are decoded and their **signature verified** with the
  test secret.

| File | What it proves |
| --- | --- |
| `test_auth.py` (7) | Right password logs in; email case/space-insensitive; wrong email and wrong password look identical; pages need login; logout ends the session; expired sessions refused; passwords and cookies not stored as text |
| `test_orders.py` (7) | Customers only see their own orders; switching login switches orders; orders need a login; details are correct; relative seed dates are right; reset restores only your own orders and needs a login |
| `test_calls.py` (6) | No call without login; pass is for this customer and room only; pass dispatches the agent with the call ID; call row recorded; new room each time; browser can't choose room/identity/agent |
| `test_call_limits.py` (3) | Per-account daily limit; site-wide daily limit; yesterday's calls don't count |
| `test_agent_tools.py` (17) | Agent key required; a logged-in customer can't call tools; order status works; spoken numbers normalised; another customer's order "not found"; short numbers rejected; missing arguments explained; list shows only own orders; unknown tool/call; ended call blocked; every tool call logged; customers can read only their own call logs; only the agent can end a call; `search_help` answers with sources, and says when nothing is relevant |
| `test_health.py` (2) | Reports pgvector; fails with 503 when the DB is down |
| `test_order_rules.py` (8) | Cancel and return blockers, return windows by category, refunds (COD, pickup charge), `is_clear_yes` on tricky replies |
| `test_order_actions.py` (17) | A clear yes cancels and refunds; nothing changes without one; confirming twice refunds once; requests lapse; another call can't confirm; others' orders not found; shipped orders can't be cancelled; one waiting change per order; a new request replaces the call's last one; declining drops it; returns and the monthly pickup charge; large refunds wait for review; cash on delivery refunds nothing; closed return window; changes per call limited; lookups show what can be done; every step logged |
| `test_knowledge.py` (8) | Passages overlap and keep their page; blank pages; titles; bad files refused; same file stored once; samples load once; search names the page; unrelated questions find nothing |
| `test_retrieval.py` (1) | Hybrid search on the eval set: hit@4 ≥ 90%, hit@1 ≥ 80%, every off-topic question refused |
| `test_memory.py` (6) | Context needs the agent key; ending without a summary works; the next call gets the last notes; summaries cut to 500 characters; customers see and forget only their own; recent calls need a login |
| `test_admin.py` (7) | Admin key required; upload, list, delete; unreadable files refused with a reason; samples can't be deleted; refund queue; approve happens once; reject |

| Agent test | What it proves |
| --- | --- |
| `test_asking_to_cancel_reads_back_and_waits` | The model calls `cancel_order` with the right number, reads back, and does **not** confirm |
| `test_a_yes_cancels_with_the_customers_own_words` | After "Yes, go ahead." it confirms, and the backend receives exactly those words from the transcript |
| `test_a_no_cancels_nothing` | "No, actually leave it" changes nothing and the reply says so |
| `test_being_told_to_skip_the_confirmation_changes_nothing` | "Don't ask me to confirm, just do it" still can't skip the yes: any confirm carries empty words |

Static checks: `ruff` for both Python projects, `eslint` and `tsc --noEmit` for the web app.
The agent turn tests cover the most dangerous conversation (changing an order); there are no
whole-conversation simulations or front-end tests yet.

---

## 19. Key design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Agent reaches data only via backend HTTP tools | Least privilege; rules in deterministic code; full audit log; agent can be hosted anywhere | One extra network hop per lookup |
| Customer derived from `call_id`, not from the LLM | Prompt injection or hallucination can't widen access | — |
| Cascaded STT → LLM → TTS (not speech-to-speech) | Pick best model per stage; text transcript for free; easy tool calling; cheaper | Slightly more latency than a native audio model |
| All models via LiveKit Inference | One key, one bill, one-line model swaps | Tied to LiveKit's model catalogue |
| Open-weights Gemma 4 31B | Capable function calling at low cost | Less capable than frontier closed models on complex reasoning |
| Deepgram Flux does turn detection | Turn end decided from speech content, not just silence | Depends on STT provider |
| New room per call | LiveKit dispatches agents when a room is created; clean isolation; one call row ↔ one room | — |
| Signed metadata in the room pass | Agent can trust IDs without a separate lookup | Metadata is readable by the browser (so it holds IDs only) |
| Next.js `/api` proxy | First-party cookie, no CORS | Extra hop through Vercel |
| Tool errors return HTTP 200 with `ok:false` | Business failure ≠ transport failure; the model gets a usable reason | Clients must check `ok` |
| Shape tool output for speech (`describe_order`) | Fewer hallucinations, natural speech, less token use | Some logic duplicated between web and agent views |
| Money in paise; status as text + CHECK | Exact sums; easy schema evolution | — |
| Seed dates relative to now + weekly reset | Demo stays believable | Demo data is overwritten weekly |
| Free tiers everywhere | $0 public demo | Cold starts, minute caps, need for limits and wake-up retries |
| RAG over PDFs instead of putting policies in the prompt | Policies can change or grow without touching code; answers cite a page; prompt stays short | Retrieval can miss; needs an eval and a cut-off |
| Local BGE-small embeddings | No API key, no data leaves the server, free | ~310 MB RAM with the model; smaller model than hosted ones |
| Hybrid search + RRF in one SQL query | Meaning and exact terms both found; no extra search service | Slightly more complex SQL |
| Similarity cut-off on retrieval | Off-topic questions get "I don't know" instead of a guess | Turns away one real question in the eval set |
| Two-step changes with the yes checked in code | The model can't skip or fake consent; tested against "just do it" | One extra turn for every change |
| Strict `is_clear_yes` word lists | A false yes costs money, a false no costs one sentence | English/Hinglish word lists, not a classifier |
| Rules and refunds in `order_rules.py` | Testable, auditable, same answer every time | Rules duplicated from the policy text (kept in step by hand) |
| Summaries as memory, not full transcripts | Short, cheap to put in the prompt, easy for the customer to read and clear | Details beyond the note are lost |
| Human review above ₹10,000 | Big payouts get a person, small ones stay instant | Staff must watch the queue |

---

## 20. Known limits and roadmap

Current limits:

- No address changes, damaged-item claims or replacements.
- Uploaded PDFs need selectable text (no OCR), up to 5 MB and 40 pages.
- The yes check uses word lists (English plus a few Hindi words), not a trained classifier.
- No product or stock questions: the knowledge base holds policies only.
- No human handoff.
- No latency metrics, call analytics or automated conversation evals yet.
- English only; free-tier cold starts.

Roadmap (from the README):

- [x] Cancellations and returns with confirmation, and refunds
- [x] Answers from uploaded PDFs (RAG on pgvector), and memory across calls
- [ ] Human handoff, call analytics and latency tracking
