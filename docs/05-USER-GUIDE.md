# User guide

How to use the Vaani voice support agent, from your first call to running your own copy.

**Live demo:** [vaani-voice-support.vercel.app](https://vaani-voice-support.vercel.app)
**Demo password for every account:** `voice-demo`

Vaani is a made-up online store. Its support line is an AI assistant you talk to out loud in
your browser. It can look up your orders, answer questions from the store's policies, cancel an
order that hasn't shipped, and book a return with a refund. It never changes anything until it
has read the change back to you and heard you say yes.

## Who this guide is for

| You are… | Read |
| --- | --- |
| Someone trying the product as a customer | [Part 1: Customers](#part-1-customers) |
| Store staff who approve refunds and manage policy PDFs | [Part 2: Admins](#part-2-admins) |
| A developer running your own copy, locally or hosted | [Part 3: Running your own copy](#part-3-running-your-own-copy) |
| Anyone stuck | [Part 4: Troubleshooting](#part-4-troubleshooting) and [Part 5: FAQ](#part-5-faq) |

## Contents

- [Part 1: Customers](#part-1-customers)
  - [What you need](#what-you-need)
  - [1. Sign in](#1-sign-in)
  - [2. The home page](#2-the-home-page)
  - [3. Start a call](#3-start-a-call)
  - [4. The call screen](#4-the-call-screen)
  - [5. Talking to the assistant](#5-talking-to-the-assistant)
  - [6. Cancelling an order](#6-cancelling-an-order)
  - [7. Returning an order](#7-returning-an-order)
  - [8. After the call](#8-after-the-call)
  - [9. Memory across calls](#9-memory-across-calls)
  - [10. Resetting the demo](#10-resetting-the-demo)
  - [Demo accounts and things to try](#demo-accounts-and-things-to-try)
  - [The store's rules at a glance](#the-stores-rules-at-a-glance)
  - [What the assistant can't do](#what-the-assistant-cant-do)
  - [Limits on calls](#limits-on-calls)
- [Part 2: Admins](#part-2-admins)
- [Part 3: Running your own copy](#part-3-running-your-own-copy)
- [Part 4: Troubleshooting](#part-4-troubleshooting)
- [Part 5: FAQ](#part-5-faq)
- [Privacy and safety](#privacy-and-safety)

---

# Part 1: Customers

## What you need

- A recent desktop or laptop browser: Chrome, Edge, Safari or Firefox. Chrome works best.
- A microphone and speakers. **Headphones are best**: with speakers, the assistant can hear its
  own voice and stop mid-sentence.
- A quiet room. Background talk or a TV can be heard as you speaking.
- Nothing to install, and no account to create: use one of the [demo accounts](#demo-accounts-and-things-to-try).

## 1. Sign in

1. Open [vaani-voice-support.vercel.app](https://vaani-voice-support.vercel.app). You land on
   the **Sign in to get help** page.
2. Under **Demo accounts**, below the form, are three customers: **Priya Sharma**, **Rahul Verma**
   and **Aisha Khan**. Click one and their email and password are filled in for you. Or type an email from the
   [table below](#demo-accounts-and-things-to-try) with the password `voice-demo`.
3. Click **Sign in**. The eye icon in the password box shows or hides the password.

If the button says **Starting up, this can take a minute…**, the free server was asleep. Wait;
it keeps trying on its own and signs you in when the server is up.

If it says **That email and password don't match an account**, check the spelling of the email
and that the password is `voice-demo`, all lower case.

## 2. The home page

After signing in you see **Welcome back, *your first name***. The page has:

| Part | What it shows |
| --- | --- |
| **Talk to Vaani Support** card | The **Start voice call** button. |
| **Try asking** | Example questions made from *your* orders, such as "Where is my order 451792?" or "Please cancel my earbuds order". Say any of them on a call. |
| **Your recent orders** | Each order's number, items, price, how it was paid and its status: Processing, Shipped, Out for delivery, Delivered, Return requested or Cancelled. Refunds show here too, with where the money goes. |
| **Your recent conversations** | A one- or two-line note about each earlier call, and the **Forget my past calls** button. See [Memory across calls](#9-memory-across-calls). |
| **Reset demo orders** | Puts this account's orders back as they started. See [Resetting the demo](#10-resetting-the-demo). |

At the top right are the light/dark theme switch and **Sign out**.

## 3. Start a call

1. Click **Start voice call**.
2. The first time, your browser asks to use your microphone. Click **Allow**. If you click
   Block by mistake, see [Microphone blocked](#part-4-troubleshooting).
3. The page shows **Connecting your call…**, then **Getting the assistant on the line…**, then
   **The assistant is ready**.
4. The assistant greets you by name and asks how it can help.

**Wait for the greeting to finish.** For the first 3 seconds that it speaks, the assistant
doesn't listen, so its own voice can't confuse it. After that you can interrupt it any time.

Each call is a new, private room that only you and the assistant can join. Opening the page
never starts a call by itself; only the button does.

## 4. The call screen

| Part | What it does |
| --- | --- |
| **Status line** | What the assistant is doing: **Listening**, **Looking into it…** (checking your account or the policies), or **Speaking**. |
| **On call** badge and timer | The time left. Demo calls end after 3 minutes; the assistant warns you 30 seconds before and then says goodbye. |
| **Microphone button** | Mutes and unmutes you. While muted, the assistant can't hear you. |
| **Chat button** | Opens a text box so you can **type** instead of speaking. Handy for order numbers, or in a noisy room. The assistant still answers out loud. |
| **End call** | Hangs up. You go back to the home page. |
| **Account activity** (marked **Logged**) | A line for every time the assistant looks something up or asks to change something, as it happens. A change waiting for your answer shows in **amber**. |
| **Live transcript** | Everything you and the assistant say, as text, updating while you talk. |

If the page shows a **Play the assistant's voice** button, your browser blocked sound from
playing on its own. Click it once.

## 5. Talking to the assistant

Speak normally, one question at a time, and let it finish its answer before the next one.

### Asking about orders

You don't need the order number. Say what you bought:

- "Where's my laptop?"
- "When will my earbuds arrive?"
- "Which courier has it? What's the tracking number?"
- "What orders do I have with you?"

If you do use a number, say it any way you like: "four five one seven nine two", or in pairs,
"forty-five, seventeen, ninety-two". The assistant reads numbers back digit by digit.

It answers with the order's status, items, the dates it was placed, shipped or delivered, the
expected delivery date, the courier and the tracking number. If an order is late, it says so.

It can only see **your own** orders. Ask about someone else's order number and it says it can't
find that order on your account, the same answer as for a number that doesn't exist.

### Asking about the store's policies

Ask about returns, refunds, delivery times and charges, warranty and repairs, payment methods,
cancellations or coupons:

- "How long do refunds take to reach my card?"
- "Can I still return my water bottles?"
- "Do you charge for delivery?"
- "What does the warranty cover?"

The answers come only from the store's policy documents, and the assistant names the one it
used ("Under our returns policy, …"). If the policies don't cover your question, it says it
doesn't have that information rather than guessing. Try "What's your policy on lost luggage?"
to see this.

### Language

The assistant listens and speaks in English. When confirming a change, it also understands a
Hindi "haan" or "ji" as yes and "nahi" as no.

## 6. Cancelling an order

You can cancel an order that **hasn't shipped yet** (status Processing).

1. Say "Cancel my earbuds" (or the order number).
2. The assistant checks the order and reads the change back, word for word, for example:
   *"Just to confirm: cancel order 5 2 9 1 0 4, boAt Airdopes 141 earbuds. 1,499 rupees will be
   refunded to your UPI account. Shall I go ahead?"*
   Under **Account activity** the request appears in amber, waiting for your answer.
3. Answer:
   - **"Yes"**, "go ahead", "confirm", "sure", "okay", "haan": the order is cancelled and the
     assistant tells you about the refund.
   - **"No"**, "wait", "actually…", "the other one", or any question: **nothing changes**. The
     assistant tells you the order is untouched. You can then ask for something different.

A yes must be clear and on its own. "Yes, but cancel the other one" counts as no, on purpose:
it's easy to ask again, but a refund can't be taken back.

If the order has already shipped, the assistant tells you it can't be cancelled and what you can
do instead (refuse it at the door, or return it after delivery).

## 7. Returning an order

You can return an order that has been **delivered**, within its return window.

1. Say "I want to return my water bottles". If you don't say why, the assistant asks.
2. It reads back the return and the refund, and waits for your yes, exactly as for a
   cancellation.
3. Say yes. The return is booked, and **a courier will collect it in 2–3 days**.

If the return isn't allowed (the window has closed, or the item can't be returned by phone), the
assistant explains why. See [the store's rules](#the-stores-rules-at-a-glance).

**Big refunds wait for a person.** If the refund is over ₹10,000, the return is booked but the
refund waits for the store's team to approve it on the [admin page](#part-2-admins). The
assistant tells you this, and the home page shows the refund as **pending review**.

## 8. After the call

Click **End call**, or say "That's all, thanks" and let the assistant say goodbye. You see a
**Call ended** message and the home page again, with:

- your orders updated: a cancelled order shows **Cancelled**, a returned one **Return
  requested**, each with its refund and where the money goes;
- a short note about the call you just had, under **Your recent conversations**.

Start another call any time, within the [daily limit](#limits-on-calls).

## 9. Memory across calls

When a call ends, the assistant writes a one- or two-sentence note about what you asked and how
it was left. On your next call (within 30 days), it reads the notes from your last 3 calls, so it
can greet you by name and say things like "Last time you asked about your laptop."

You can see every note under **Your recent conversations**. Click **Forget my past calls** to
clear them all. The next call starts fresh.

## 10. Resetting the demo

The demo accounts are shared by everyone who tries the site. Click **Reset demo orders** on the
home page to put this account's orders back as they started, so a cancelled order can be
cancelled again. Please reset (and **Forget my past calls**) when you're done, so the next
visitor gets a clean demo. The live site also resets itself every Monday.

## Demo accounts and things to try

All passwords are `voice-demo`.

| Account | Orders |
| --- | --- |
| **Priya Sharma**, priya@example.com | **529104**: earbuds ordered yesterday, paid by UPI, not shipped. **451792**: a laptop ordered 6 days ago, shipped with Blue Dart. **462038**: two water bottles, delivered 3 days ago. |
| **Rahul Verma**, rahul@example.com | **318460**: ₹26,990 headphones, delivered 8 days ago. **318547**: a phone case, cash on delivery, not shipped. |
| **Aisha Khan**, aisha@example.com | **207315**: an induction cooktop, delivered 45 days ago. **207388**: an air fryer, cancelled. |

Order dates are always counted back from today, so "ordered yesterday" stays true.

**As Priya**

| Say | What happens |
| --- | --- |
| "Where's my laptop?" | Shipped with Blue Dart, with the expected delivery date. |
| "What about order 318460?" | That's Rahul's. The assistant can't find it on her account. |
| "How long do refunds take to reach my card?" | Answered from the payments policy, which it names. |
| "What's your policy on lost luggage?" | Not in any policy, so it says it doesn't know. |
| "Cancel my earbuds", then "Yes" | Cancelled, ₹1,499 back to UPI. Shows on the home page after the call. |
| "Cancel my laptop" | Refused: it has already shipped. |
| "I want to return the water bottles" | Return booked after your yes. |
| Call again | It greets her by name and remembers the last call. |

**As Rahul**

| Say | What happens |
| --- | --- |
| "Return my headphones, they hurt my ears", then "Yes" | Booked, but the ₹26,990 refund is over ₹10,000, so it waits on the admin page. |
| "Cancel the phone case", then "Yes" | Cancelled. Nothing to refund: it was cash on delivery. |

**As Aisha**

| Say | What happens |
| --- | --- |
| "Can I return my induction cooktop?" | Refused: its 30-day window closed. |
| "Cancel my air fryer" | Already cancelled. |

## The store's rules at a glance

These are checked by the store's system, not by the AI, so the assistant can't bend them.

| Rule | Detail |
| --- | --- |
| Cancelling | Only before the order ships. |
| Return window | 10 days from delivery for electronics, 30 days for most other items. An order with both uses the shorter one. |
| Not returnable by phone | Non-returnable items and large appliances. Damaged or faulty items are reported from My Orders on the website, with a photo. |
| Where the refund goes | Back to the card or UPI account you paid with (5–7 business days), or to your Vaani Wallet (instant). |
| Cash on delivery | Cancelling refunds nothing, since nothing was paid. A return is refunded to your Vaani Wallet. |
| Return pickup | The first return in a month is free. After that, ₹49 is taken from the refund. |
| Refunds over ₹10,000 | Wait for a person to approve them. |
| Changes per call | At most 3. |
| Waiting for your yes | A change you haven't answered lapses after 5 minutes. Only one change per order can wait at a time. |

## What the assistant can't do

It says so plainly when asked to:

- change a delivery address;
- report a damaged or faulty item, or replace an item (do that from My Orders, with a photo);
- answer questions about products or stock;
- transfer you to a person, put you on hold or call you back;
- make exceptions, give discounts or promise refunds the rules don't allow.

## Limits on calls

The live demo runs on free plans, so calls are capped:

| Limit | Live demo |
| --- | --- |
| Length of one call | 3 minutes (warning at 2:30) |
| Calls per account per day | 3 |
| Calls for the whole site per day | 10 |

Days are counted in UTC, so counts reset at midnight UTC (5:30 am in India). When a limit is
reached, **Start voice call** shows **Demo call limit reached** and says which limit. Each demo
account has its own 3 calls, so if Priya is used up, try Rahul or Aisha.

---

# Part 2: Admins

The admin page is for store staff. It isn't linked from the customer site.

## Opening the admin page

1. Go to `/admin` on the site: [vaani-voice-support.vercel.app/admin](https://vaani-voice-support.vercel.app/admin),
   or http://localhost:3000/admin on your own computer.
2. Enter the admin key (`ADMIN_API_KEY`):
   - on your own computer, `local-admin-key` unless you changed it in `.env`;
   - on the hosted site, the value on the backend service's **Environment** page in Render.
3. The key is kept only for that browser tab. Close the tab to lock the page again. If it says
   **That admin key isn't right**, check for extra spaces.

## Approving or rejecting refunds

Refunds over ₹10,000 wait here. Each one shows:

- the customer, order and item;
- whether it's a **Return** or a **Cancellation**, and the reason the customer gave;
- the amount and where it would go;
- **the exact words the customer said yes with**, taken from the call transcript.

Click **Approve** to release the refund, or **Reject** to refuse it. The customer sees the new
status on their home page. If you see **That decision didn't reach the backend**, try again.

## Managing policy PDFs

The assistant answers policy questions only from the PDFs listed here. Four samples come built
in: returns and refunds, shipping and delivery, warranty and repairs, and payments and
cancellations. The samples can't be removed.

**To add a policy:** click **Upload a PDF** and choose a file. The page shows **Reading the
PDF…** while it splits the file into passages and indexes them. The assistant can use it from
the very next question, with no restart.

The PDF must:

- have selectable text (scanned images of pages aren't read);
- be at most 5 MB and 40 pages.

**To remove a policy you uploaded:** click **Remove** next to it. The assistant stops using it
straight away.

**Tips for PDFs that answer well**

- Give it a clear title, since the assistant names the policy it used.
- Write plainly, with the exact terms customers use ("EMI", "Vaani Protect").
- Keep one topic per section. The assistant reads passages of about 60 words, so a fact
  that needs three paragraphs of context is harder to find.
- Don't contradict another PDF. If two disagree, the assistant may quote either.

---

# Part 3: Running your own copy

This part is for developers. The [README](../README.md) has the same steps with more detail on
deployment, and [01-ARCHITECTURE.md](01-ARCHITECTURE.md) explains how it works inside.

## The pieces

| Folder | What it is |
| --- | --- |
| `web/` | The website (Next.js). Sign-in, home page, call screen, admin page. |
| `agent/` | The voice assistant (LiveKit Agents). Joins each call, listens, thinks and speaks. |
| `backend/` | The API (FastAPI). Login, orders, the rules for changes, policy search, call records and memory. |
| `docker-compose.yml` | The local database (PostgreSQL 17 with pgvector), on port **5434**. |

## What you need

- Docker
- [uv](https://docs.astral.sh/uv/) for Python
- [nvm](https://github.com/nvm-sh/nvm) for Node
- LiveKit's command-line tool: `brew install livekit-cli`
- A free [LiveKit Cloud](https://cloud.livekit.io) project. Its keys are the only ones you
  need: LiveKit hosts the speech-to-text, language and voice models.

## Set up once

From the project folder:

```bash
cp .env.example .env
```

Fill in `.env`:

| Setting | What to put |
| --- | --- |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | From your LiveKit project, under Settings → API keys. |
| `AGENT_API_KEY` | A new random value. The backend won't start without it. Make one with `openssl rand -hex 32`. |
| `ADMIN_API_KEY` | The admin page key. `local-admin-key` is fine on your own computer; empty turns the admin page off. |
| `LIVEKIT_AGENT_DEPLOYMENT` | Leave it as `dev-local`. |
| `DATABASE_URL`, `BACKEND_URL` | Leave as they are for local use. |

Start the database:

```bash
docker compose up -d --wait
```

## Start it (three terminals)

Start each from the project folder, in its own terminal.

**1. Backend**

```bash
cd backend
uv run alembic upgrade head
uv run python -m app.seed
uv run python -m app.knowledge.load_samples
uv run uvicorn app.main:app --reload
```

The first `load_samples` downloads the embedding model, about 70 MB. Check
http://localhost:8000/health shows `"status": "ok"`. Next time you only need the last line.

**2. Website**

```bash
cd web
nvm install
corepack enable
pnpm install
pnpm dev
```

Open http://localhost:3000 and sign in with a [demo account](#demo-accounts-and-things-to-try).
Next time you only need `pnpm dev`.

**3. Voice assistant**

```bash
cd agent
uv run --env-file ../.env lk agent dev --legacy-auth
```

Calls from the website now reach it. It also prints an **Agent console** link: open it in a
browser where you're signed in to LiveKit to talk to the assistant without the website and
without a time limit. Restart the agent after changing `.env`.

## Everyday tasks

| To… | Do this |
| --- | --- |
| Reset all demo customers and orders | `cd backend && uv run python -m app.seed` |
| Load the sample policies again | `cd backend && uv run python -m app.knowledge.load_samples` (skips ones already loaded) |
| Try the API by hand | Open http://localhost:8000/docs. Use **POST /auth/login**, then **GET /orders** or **POST /calls**. Every endpoint is documented there. |
| See what the assistant looked up on a call | **GET /calls/{call_id}/tool-calls** in the API docs. |
| Raise the call limits locally | Set `MAX_CALL_SECONDS`, `CALLS_PER_CUSTOMER_PER_DAY` and `CALLS_PER_DAY` in `.env`, then restart the backend. |
| Check retrieval quality | `cd backend && uv run python -m app.knowledge.evaluate` |
| Run all checks | See below. |

```bash
(cd backend && uv run pytest && uv run ruff check .)
(cd agent && uv run ruff check . && uv run pytest)
(cd web && pnpm lint && pnpm typecheck)
```

The backend tests use their own database, so your demo data isn't touched. The agent tests call
the real language model, so they need the LiveKit keys and skip without them.

## Settings reference

| Setting | Default | What it does |
| --- | --- | --- |
| `MAX_CALL_SECONDS` | 180 | Call length. The assistant warns 30 seconds before the end. |
| `CALLS_PER_CUSTOMER_PER_DAY` | 3 | Calls one account can start per UTC day. |
| `CALLS_PER_DAY` | 10 | Calls the whole site can start per UTC day. |
| `ADMIN_API_KEY` | `local-admin-key` | The admin page key. Empty turns the admin API off. |
| `COOKIE_SECURE` | off | Set to `true` on a hosted backend served over HTTPS. |
| `BACKEND_URL` (web) | `http://localhost:8000` | Where the website forwards `/api/*` requests. |

## Making it your own store

| To change… | Edit |
| --- | --- |
| The store's name on the website | `web/lib/brand.ts` |
| The name in refund wording | `backend/app/order_rules.py` and `backend/app/agent_tools.py` |
| Return windows, pickup charge, refund times | `backend/app/order_rules.py` |
| The sample policies | `backend/app/knowledge/samples/*.md`, then rebuild the PDFs with `uv run python -m app.knowledge.make_samples` |
| Customers and orders | `backend/app/seed.py` |
| How the assistant speaks, and its voice and models | `agent/src/agent.py` |

## Putting it online

The live demo runs on four free services: the website on Vercel, the backend on Render, the
database on Neon and the assistant on LiveKit Cloud. Follow **Deploy it** in the
[README](../README.md#deploy-it) step by step, in its order. Type secrets only into each
service's own dashboard, never into a committed file.

---

# Part 4: Troubleshooting

| Problem | What to do |
| --- | --- |
| Sign-in says **Starting up, this can take a minute…** | The free backend was asleep. Wait up to a minute; it signs you in on its own. |
| **Support is temporarily unavailable** | The site can't reach the backend. Try again in a few minutes. Running it yourself? Check http://localhost:8000/health. |
| **That email and password don't match an account** | Use a demo email exactly as listed, and the password `voice-demo`. |
| **Microphone blocked** | Click the lock or camera icon in the address bar, set Microphone to **Allow**, reload, and start the call again. On a Mac, also check System Settings → Privacy & Security → Microphone for your browser. |
| **No microphone found** | Plug in or turn on a microphone, then try again. |
| **Demo call limit reached** | You've used today's calls. Try another demo account, or wait until midnight UTC. |
| **Please log in again** | Your login expired. Sign in again. |
| **Couldn't start the call** | The backend or LiveKit couldn't be reached. Try again; if you run it yourself, check the backend is up and the LiveKit keys are in `.env`. |
| Stuck on **Getting the assistant on the line…** | The assistant isn't running. Locally, start it (step 3 above) and check `LIVEKIT_AGENT_DEPLOYMENT` is `dev-local`. Hosted, check it's running under Agents in the LiveKit Cloud dashboard. |
| You can't hear the assistant | Click **Play the assistant's voice** if shown, check the volume and the output device, and that the tab isn't muted. |
| The assistant keeps stopping mid-sentence | It's hearing itself or the room. Use headphones, lower the volume, or move somewhere quieter. |
| It doesn't respond when you speak | Check you aren't muted, and that the browser is using the right microphone. Or open the chat and type. |
| It mishears an order number | Say it in pairs ("forty-five, seventeen, ninety-two"), name the item instead ("my laptop"), or type it in the chat. |
| It says it can't find your order | It only sees the signed-in account's orders. Check the number, or sign in as the right account. |
| A cancel or return didn't happen | It only happens after a clear yes. Check **Account activity**: if the request was dropped, ask again and answer just "yes". |
| An order can't be cancelled again | Click **Reset demo orders** on the home page. |
| The call ended by itself | Demo calls last 3 minutes. Start a new one. |

---

# Part 5: FAQ

**Is this a real store? Will anything be charged or shipped?**
No. Vaani, its customers and its orders are made up. No money moves and nothing ships.

**Am I talking to a person?**
No. It's an AI assistant, and it says so if asked. It can't transfer you to a person.

**Can it see other customers' orders?**
No. The system works out who you are from the call itself, and only ever gives the assistant
your own orders. Even the AI can't ask for someone else's.

**Can it cancel or refund something by mistake?**
It's built so it can't. The AI can only *ask* for a change. The store's system checks the rules
and works out the refund, and the change happens only after your own words, taken from the
transcript, are a clear yes.

**Where do its policy answers come from?**
Only from the store's policy PDFs. It names the policy it used, and says it doesn't know when
they don't cover your question.

**Can I type instead of talking?**
Yes. Open the chat on the call screen and type. The assistant still answers out loud.

**Does it work on my phone?**
The site opens on phones, but it's designed for a desktop or laptop browser. On a phone, use
headphones and allow the microphone.

**Does it remember me?**
Yes, through short notes about your last 3 calls in the past 30 days. You can see and clear
them with **Forget my past calls**.

**Why only 3 minutes?**
The demo runs on free plans with about an hour of AI speech a month, so calls are kept short.
Your own copy can allow longer calls.

---

# Privacy and safety

- The assistant sees only the signed-in customer's orders, and only during that call.
- Every lookup and every change request, confirmed or refused, is logged and shown under
  **Account activity**.
- Passwords are stored only as Argon2 hashes, and the login cookie can't be read by page scripts.
- Your speech is turned into text, answered and spoken by models that LiveKit hosts. Policy
  search itself runs inside the store's own server.
- LiveKit keeps each call's recording and transcript for 30 days.
- Memory notes are visible on your home page and can be cleared at any time.
- Large refunds always wait for a person.
