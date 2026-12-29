# Architecture: Meridian voice support agent

> Describes the code as of commit `6bc6317` (28 December 2026). When the knowledge base
> (RAG) and call memory land, update the "not used yet" and roadmap sections.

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
- answers out loud (text-to-speech),
- and can be interrupted mid-sentence, like a real person.

While talking, the page shows a **live transcript**, a **countdown timer**, and an
**Account activity** panel that lists every lookup the assistant made on the account. Every
lookup is also written to an audit table in the database.

What it can do today: order status, items, dates, expected delivery, courier, tracking number,
"is it late?", listing recent orders, policy answers from PDFs, memory of earlier calls, and
cancellations and returns with refunds after a spoken yes (see the README's "How changes are
kept safe"). What it deliberately cannot do yet: change addresses, handle damaged items or hand
off to a human (it says so plainly).

---

## 2. The big picture

Four running parts, plus a database:

```mermaid
flowchart LR
    subgraph Browser["Customer's browser"]
        UI["Next.js pages<br/>(React 19)"]
        LKC["LiveKit client SDK<br/>(WebRTC)"]
    end

    subgraph Vercel["Vercel"]
        NEXT["Next.js server<br/>SSR + /api/* proxy"]
    end

    subgraph Render["Render"]
        API["FastAPI backend<br/>auth · orders · calls · agent tools"]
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
    API -- "signs room pass (JWT)<br/>+ agent dispatch" --> LKC
    LKC <-- "WebRTC audio + text streams" --> SFU
    SFU <-- "audio + data" --> WORKER
    WORKER <-- "streaming STT / LLM / TTS" --> INF
    WORKER -- "HTTPS POST /agent/tools/*<br/>(Bearer AGENT_API_KEY)" --> API
```

The single most important rule of the design:

> **The language model never touches the database and never decides business rules.**
> The agent can only call two narrow backend endpoints, and the backend works out *whose* data
> to show from the call ID. Ownership, validation and logging all happen in ordinary,
> tested Python code.

### Responsibilities at a glance

| Part | Runs on | Owns | Never does |
| --- | --- | --- | --- |
| Web app (`web/`) | Vercel | Pages, login form, call UI, transcript, activity panel | Talk to the DB; choose a room or identity |
| Backend (`backend/`) | Render | Login, sessions, orders, call creation, room passes, agent tools, audit log, limits | Handle audio |
| Agent worker (`agent/`) | LiveKit Cloud | The conversation: listening, deciding, tool calls, speaking, time limit | Read the DB directly; trust anything except the signed call metadata |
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
| Migrations | Alembic | 1.20+ | Versioned schema changes (`0001`→`0003`) |
| Settings | pydantic-settings | — | Typed env vars, fails fast if a secret is missing |
| Password hashing | Argon2 (`argon2-cffi`) | — | Modern memory-hard password hash |
| LiveKit server SDK | `livekit-api` | 2.x | Signs room access tokens (JWT) and agent dispatch |
| Voice agent framework | LiveKit Agents (Python) | 1.9.6 | Handles the audio pipeline, turn-taking, interruptions, tool calling |
| Speech-to-text | Deepgram **Flux** (`deepgram/flux-general-en`) | via LiveKit Inference | Streaming STT with built-in end-of-turn detection |
| Language model | Google **Gemma 4 31B instruct** (`google/gemma-4-31b-it`) | via LiveKit Inference | Open-weights model with function calling |
| Text-to-speech | Cartesia **Sonic 3.6**, voice "Jacqueline" | via LiveKit Inference | Low-latency natural voice |
| HTTP client (agent→backend) | httpx (async) | 5-second timeout | Async, timeouts |
| Database | PostgreSQL 17 + pgvector | Docker locally, Neon in prod | Relational data; pgvector ready for knowledge-base search |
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
│   ├── src/agent.py              Session setup, prompt, tools, time limit, greeting
│   ├── src/backend.py            HTTP client for the backend's tool endpoints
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
│   ├── app/orders.py             GET /orders (own orders only)
│   ├── app/calls.py              POST /calls (room pass + agent dispatch), call log
│   ├── app/agent_tools.py        POST /agent/tools/{tool}, call-ended, audit log
│   ├── app/seed.py               Demo customers & orders (dates relative to today)
│   ├── migrations/versions/      0001 pgvector · 0002 core tables · 0003 tool_calls
│   ├── tests/                    38 async API tests on a throwaway database
│   └── Dockerfile                Runs migrations, then uvicorn
│
└── web/                          THE WEBSITE (Next.js)
    ├── app/page.tsx              Home/call page (server-checks login first)
    ├── app/login/page.tsx        Sign-in page
    ├── next.config.ts            /api/* → backend rewrite
    ├── lib/                      backend URL, brand, formatting, server-side fetchers
    ├── components/app/           Project-specific UI (login, home, call, orders)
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
| `/` | `app/page.tsx` | Server | Calls `getLogin()`; logged-out → redirect to `/login`; backend down → friendly alert; otherwise fetches orders on the server and renders `CallScreen`. |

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
  customer's own orders** (e.g. "Where is my order 451792?"), and the order list.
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
    sends after each tool call and shows ✓/✗ + summary + time.
  - **Live transcript**: `useSessionMessages()` merges the user's and agent's transcriptions
    (and typed chat) into one scrolling conversation.
- **`useAgentErrors`**: if the agent enters the `failed` state, shows a toast with reasons and
  ends the session.

### 5.4 Branding

`lib/brand.ts` holds the store name ("Meridian", "Meridian Market", "Meridian Support"); every
page reads it.

---

## 6. Component 2: the backend API (`backend/`)

A FastAPI app (`app/main.py`) with four routers and a health check.

### 6.1 Modules

| Module | Responsibility |
| --- | --- |
| `config.py` | `Settings` (pydantic-settings). Reads env vars, or the project-root `.env` locally. Required: `DATABASE_URL`, `LIVEKIT_URL/API_KEY/API_SECRET`, `AGENT_API_KEY`. The app refuses to start if any is missing. |
| `database.py` | `create_async_engine(..., pool_pre_ping=True)`, `async_sessionmaker`, and `SessionDep` — a FastAPI dependency that yields one DB session per request. |
| `models.py` | SQLAlchemy 2 typed models (see [§9](#9-component-5-the-database)). |
| `auth.py` | Email + password login, Argon2 verification, session token in an HttpOnly cookie, `current_customer` dependency (`CurrentCustomer`) used by every customer route. |
| `orders.py` | `GET /orders`: the logged-in customer's orders, newest first, with items (eager-loaded with `selectinload`). |
| `calls.py` | `POST /calls`: checks daily limits, creates a `Call` row, names a fresh room, signs the LiveKit pass with an embedded agent dispatch. `GET /calls/{id}/tool-calls`: the customer's own call audit log. |
| `agent_tools.py` | `POST /agent/tools/{tool}` (agent-only), `POST /agent/calls/{id}/ended` (agent-only), the tool registry, the order "describer" that shapes data for the LLM, and the audit logging. |
| `seed.py` | Idempotent demo data. Dates are counted back from *now*, so "ordered last week" is always true. |

### 6.2 Dependency injection pattern

FastAPI dependencies keep security rules in one place:

- `SessionDep` → one async DB session per request.
- `CurrentCustomer` → resolves the cookie to a customer or raises 401. Any route that takes
  `customer: CurrentCustomer` is automatically login-protected and scoped.
- `Depends(require_agent)` → checks the `Authorization: Bearer <AGENT_API_KEY>` header with a
  **constant-time comparison** (`secrets.compare_digest`).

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
    "list_orders": Tool(NoArguments, list_orders),
    "get_order":   Tool(OrderNumberArguments, get_order),
}
```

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
- every result includes **`today`**, so the model can say "in two days" correctly.

`list_orders` returns only brief fields (number, status, items, placed date), max 10, newest
first. `get_order` strips non-digits from the spoken order number ("451 792", "4-5-1-7-9-2" →
"451792") and insists on six digits.

---

## 7. Component 3: the voice agent worker (`agent/`)

### 7.1 Process model

```python
server = AgentServer(num_idle_processes=1, initialize_process_timeout=60)

@server.rtc_session(agent_name="support-agent")
async def handle_call(ctx: JobContext): ...
```

- The worker registers with LiveKit under the agent name **`support-agent`**, in a
  **deployment** (`dev-local` on a laptop, `production` on LiveKit Cloud).
- When a room is created with a matching dispatch, LiveKit sends the worker a **job**.
- Each job (call) runs in **its own process**, so one crashing call can't take down another.
- **One idle process is kept warm** (`num_idle_processes=1`), because loading the speech
  libraries takes seconds; the first load is allowed up to 60 s.

### 7.2 What happens inside `handle_call`

1. **Read the call metadata** (`ctx.job.metadata`) that the backend signed into the room pass:
   `call_id`, `customer_id`, `max_call_seconds`. Calls from LiveKit's own test console have
   none, so the agent then runs without tools.
2. **Build the `AgentSession`** — the voice pipeline:

   ```python
   AgentSession(
       stt=inference.STT(model="deepgram/flux-general-en"),
       llm=inference.LLM(model="google/gemma-4-31b-it"),
       tts=inference.TTS(model="cartesia/sonic-3.6", voice=VOICE),
       turn_handling=TurnHandlingOptions(turn_detection="stt"),
   )
   ```

   All three models run on **LiveKit Inference**, so the only key the agent needs is the
   LiveKit key. `turn_detection="stt"` means Deepgram Flux itself decides when the customer has
   finished their turn.
3. **Create the `Backend` client** (if there is a `call_id`) and register a **shutdown
   callback** that tells the backend the call ended and closes the HTTP client.
4. **Start the session** with `SupportAgent` (instructions + tools) in the room.
5. **Start the time-limit timer** *before* the greeting, so it matches the countdown on screen.
6. **Say the greeting**: "Hi, this is the AI assistant for customer support. How can I help you today?"

### 7.3 `SupportAgent` and its tools

`SupportAgent(Agent)` holds the system **instructions** (see the AI concepts document) and two
methods decorated with `@function_tool()`:

| Tool (LLM name) | Backend tool | Arguments | When the prompt says to use it |
| --- | --- | --- | --- |
| `list_orders` | `list_orders` | none | The customer doesn't know the order number, or asks about orders in general |
| `get_order_status` | `get_order` | `order_number: str` | The customer gives an order number |

The LiveKit framework turns each method's **name, type hints and docstring** into the JSON
schema the LLM sees. Both tools call the private `_use()` helper, which:

1. refuses politely (`ToolError`) if the call isn't linked to a customer;
2. calls `Backend.use_tool()` → `POST /agent/tools/{tool}`;
3. on `ToolRefused` (backend `ok: false`) → shows a ✗ on screen and raises `ToolError(reason)`
   so **the model hears the reason** and can tell the customer;
4. on `BackendUnavailable` (timeout, network, non-200) → logs, shows "Couldn't reach the order
   system", raises `ToolError("The order system can't be reached right now.")`;
5. on success → shows a ✓ with the summary and returns the result dict to the model.

**On-screen activity** (`_show_activity`) sends a small JSON message
`{id, tool, summary, ok, at}` over a LiveKit **text stream** on topic `support.activity`.
It is best-effort: a failure is logged and never breaks the call.

### 7.4 `backend.py` — the agent's only door to data

`Backend` wraps an `httpx.AsyncClient` with the base URL, the `Authorization: Bearer` agent key
and a **5-second timeout**. It maps responses to exactly three outcomes: result, `ToolRefused`
(the model should hear this), or `BackendUnavailable` (infrastructure problem).

### 7.5 Time limit (`end_at_time_limit`)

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

PostgreSQL 17 with the **pgvector** extension enabled (migration `0001`). pgvector is not used
by any table yet; it is in place for the planned knowledge-base search (RAG). The `/health`
endpoint checks it is enabled.

### 9.1 Entity-relationship diagram

```mermaid
erDiagram
    customers ||--o{ orders : places
    customers ||--o{ login_sessions : "logs in with"
    customers ||--o{ calls : starts
    orders ||--|{ order_items : contains
    calls ||--o{ tool_calls : "audit log"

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
        string status "placed, shipped, out_for_delivery, delivered or cancelled (CHECK)"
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

### 9.3 Migrations

| Revision | Creates |
| --- | --- |
| `0001` | `CREATE EXTENSION vector` |
| `0002` | `customers`, `calls`, `login_sessions`, `orders`, `order_items` |
| `0003` | `tool_calls` |

The backend container runs `alembic upgrade head` every time it starts, so the database is
always at the latest schema.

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
    W->>W: handle_call: parse metadata, build AgentSession, start timer
    W->>LK: join room, publish voice track
    W-->>B: "Hi, this is the AI assistant for customer support..."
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
    W->>W: shutdown callbacks: cancel timer
    W->>API: POST /agent/calls/{id}/ended (Bearer agent key)
    API->>API: calls.ended_at = now
    Note over API: any later tool call on this call → 409 Conflict
```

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
| POST | `/calls` | cookie | Start a call: room pass + agent dispatch | 201, 401, 429 |
| GET | `/calls/{call_id}/tool-calls` | cookie | Own call's audit log | 200, 404 (also for others' calls) |
| POST | `/agent/tools/{tool}` | agent key | Run `list_orders` / `get_order` for a call | 200 `{ok,...}`, 401, 404, 409 |
| POST | `/agent/calls/{call_id}/ended` | agent key | Mark call ended | 204, 401, 404 |

From the browser, every path is called with the `/api` prefix (e.g. `/api/calls`).

---

## 12. Security model

### 12.1 Trust boundaries

```mermaid
flowchart LR
    subgraph Untrusted
        BR["Browser<br/>(anything it sends)"]
        LLMX["LLM output<br/>(tool arguments)"]
    end
    subgraph Trusted
        BE["Backend<br/>(decides identity, ownership, limits)"]
        JWT["Signed room pass<br/>(only backend has the secret)"]
    end
    BR -->|cookie only| BE
    BE --> JWT
    JWT -->|metadata trusted by agent| AG["Agent"]
    LLMX -->|validated + scoped by call_id| BE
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

---

## 13. Cost control and demo limits

Every call minute uses paid speech and AI models (the free LiveKit plan has roughly an hour a
month), so the public demo is capped:

| Setting | Default | Enforced by |
| --- | --- | --- |
| `MAX_CALL_SECONDS` | 180 | Agent timer (warns at −30 s, then hangs up); web countdown |
| `CALLS_PER_CUSTOMER_PER_DAY` | 3 | Backend `POST /calls` → 429 |
| `CALLS_PER_DAY` | 10 | Backend `POST /calls` → 429 |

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
| `MAX_CALL_SECONDS`, `CALLS_PER_CUSTOMER_PER_DAY`, `CALLS_PER_DAY` | backend | Demo limits |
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
    GH -->|render.yaml Blueprint,<br/>only on backend/** changes| R["Render (Singapore, free)<br/>backend Docker image<br/>alembic upgrade head → uvicorn"]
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
| Backend | Render free web service | `backend/Dockerfile` (multi-stage, uv, non-root) | Render dashboard; `AGENT_API_KEY` generated by Render |
| Database | Neon | — | connection string copied into Render and GitHub secrets |
| Agent | LiveKit Cloud agent hosting | `agent/Dockerfile` built by LiveKit | `lk agent create` / `update-secrets` from `.env.production` (git-ignored) |
| Demo data | GitHub Actions | `uv sync`, `alembic upgrade head`, `python -m app.seed` | repo secret `DATABASE_URL` |

The backend container trusts proxy headers (`--proxy-headers --forwarded-allow-ips='*'`) so it
sees the real scheme (HTTPS) behind Render's proxy.

Live demo: <https://meridian-voice-support.vercel.app>

---

## 17. Local development

```
Terminal 1:  cp .env.example .env ; docker compose up -d --wait
Terminal 2:  cd backend ; uv run alembic upgrade head ; uv run python -m app.seed ; uv run uvicorn app.main:app --reload
Terminal 3:  cd web ; nvm install ; corepack enable ; pnpm install ; pnpm dev
Terminal 4:  cd agent ; uv run --env-file ../.env lk agent dev --legacy-auth
```

Open <http://localhost:3000>, sign in as `priya@example.com` / `voice-demo`, start a call.
`lk agent dev` also prints an **Agent console** link for talking to the agent without the
website (no tools, no time limit).

---

## 18. Testing strategy

- **38 backend tests** in 6 files (`backend/tests/`), all async, using `httpx.AsyncClient` with
  `ASGITransport` (calls the FastAPI app in-process, no server needed).
- They run against a **separate database** `voice_agent_test`, dropped and recreated each run
  **using the real Alembic migrations**, so migrations are tested too.
- Each test gets fresh demo data (`TRUNCATE customers CASCADE` + seed).
- LiveKit settings are fake; room passes are decoded and their **signature verified** with the
  test secret.

| File | What it proves |
| --- | --- |
| `test_auth.py` (7) | Right password logs in; email case/space-insensitive; wrong email and wrong password look identical; pages need login; logout ends the session; expired sessions refused; passwords and cookies not stored as text |
| `test_orders.py` (5) | Customers only see their own orders; switching login switches orders; details are correct; relative seed dates are right |
| `test_calls.py` (6) | No call without login; pass is for this customer and room only; pass dispatches the agent with the call ID; call row recorded; new room each time; browser can't choose room/identity/agent |
| `test_call_limits.py` (3) | Per-account daily limit; site-wide daily limit; yesterday's calls don't count |
| `test_agent_tools.py` (15) | Agent key required; a logged-in customer can't call tools; order status works; spoken numbers normalised; another customer's order "not found"; short numbers rejected; missing arguments explained; list shows only own orders; unknown tool/call; ended call blocked; every tool call logged; customers can read only their own call logs; only the agent can end a call |
| `test_health.py` (2) | Reports pgvector; fails with 503 when the DB is down |

Static checks: `ruff` for both Python projects, `eslint` and `tsc --noEmit` for the web app.
There are no automated tests of the conversation itself yet (see roadmap: evals/simulations).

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

---

## 20. Known limits and roadmap

Current limits:

- No address changes, damaged-item claims or replacements.
- No product or stock questions: the knowledge base holds policies only.
- No human handoff.
- No latency metrics, call analytics or automated conversation evals yet.
- English only; free-tier cold starts.

Roadmap (from the README):

- [x] Cancellations and returns with confirmation, and refunds
- [x] Answers from uploaded PDFs (RAG on pgvector), and memory across calls
- [ ] Human handoff, call analytics and latency tracking
