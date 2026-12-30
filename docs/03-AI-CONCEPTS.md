# AI and voice concepts used in this project

> Describes the code as of commit `6bc6317` (28 December 2026). When the knowledge base
> (RAG) and call memory land, update the "not used yet" and roadmap sections.

Every AI, voice and real-time concept the project uses: what it is, **where** it lives in the
code, and **how** it is used here. Concepts are grouped in the order a call flows through them.
Section 8 lists concepts that are prepared for or planned but **not yet used**, so you can be
accurate in interviews.

See also [01-ARCHITECTURE.md](01-ARCHITECTURE.md) and
[02-PROJECT-GUIDE-AND-INTERVIEW-QA.md](02-PROJECT-GUIDE-AND-INTERVIEW-QA.md).

---

## Contents

1. [Summary table](#1-summary-table)
2. [Voice agent architecture](#2-voice-agent-architecture)
3. [Listening: speech-to-text and turn-taking](#3-listening-speech-to-text-and-turn-taking)
4. [Thinking: the language model](#4-thinking-the-language-model)
5. [Acting: tools and agentic behaviour](#5-acting-tools-and-agentic-behaviour)
6. [Speaking: text-to-speech](#6-speaking-text-to-speech)
7. [Running AI in production](#7-running-ai-in-production)
8. [Prepared or planned, not used yet](#8-prepared-or-planned-not-used-yet)
9. [How the concepts connect in one call](#9-how-the-concepts-connect-in-one-call)

---

## 1. Summary table

| # | Concept | Where | How it is used |
| --- | --- | --- | --- |
| 2.1 | Voice AI agent | `agent/src/agent.py` | The whole worker: listens, decides, acts, speaks |
| 2.2 | Cascaded STT → LLM → TTS pipeline | `AgentSession(stt=…, llm=…, tts=…)` | Three specialised models chained, all streaming |
| 2.3 | Agent framework / orchestration | LiveKit Agents 1.9.6 | Runs the pipeline, turn-taking, tool loop |
| 2.4 | Real-time media (WebRTC, SFU, rooms) | LiveKit Cloud; `web/components/app/call.tsx` | Carries audio between browser and agent |
| 2.5 | Agent dispatch, jobs, workers | `@server.rtc_session(agent_name="support-agent")`, `backend/app/calls.py` | One process per call, sent to a new room |
| 2.6 | Hosted inference gateway | `inference.STT/LLM/TTS` (LiveKit Inference) | One key for all three models |
| 3.1 | Speech-to-text (ASR), streaming | `inference.STT(model="deepgram/flux-general-en")` | Turns the customer's speech into text |
| 3.2 | Turn detection / endpointing | `TurnHandlingOptions(turn_detection="stt")` | Deepgram Flux decides when the customer finished |
| 3.3 | Voice activity detection (VAD) | LiveKit Agents internals | Detects speech vs silence for interruptions |
| 3.4 | Barge-in / interruption handling | LiveKit defaults; `allow_interruptions=False` for goodbye | Agent stops when talked over |
| 3.5 | False interruptions and backchannels | LiveKit defaults | "uh-huh" doesn't stop the agent; resumes after noise |
| 3.6 | Acoustic echo cancellation (AEC) warm-up | LiveKit default 3 s | Agent ignores interruptions while echo cancellation settles |
| 3.7 | Live transcription | LiveKit → `useSessionMessages` in `call-view.tsx` | Live transcript panel |
| 4.1 | Large language model (instruction-tuned, open weights) | `inference.LLM(model="google/gemma-4-31b-it")` | Decides what to say and which tool to call |
| 4.2 | System prompt / instructions | `INSTRUCTIONS` in `agent.py` | Role, voice style, scope, failure handling |
| 4.3 | Prompt engineering for voice | `INSTRUCTIONS` "How to speak" | Short, spoken, no markdown, digits read out |
| 4.4 | Persona and AI disclosure | `INSTRUCTIONS`, `GREETING`, login footer | Never claims to be human |
| 4.5 | Scope limiting / refusal behaviour | `INSTRUCTIONS` "What you can't do yet" | Says plainly what it can't do |
| 4.6 | Conversation context (short-term memory) | `AgentSession` chat context | Remembers earlier turns within a call |
| 4.7 | Grounding and hallucination control | `INSTRUCTIONS` + `describe_order` | Answers only from tool results |
| 4.8 | Context engineering (shaping data for the model) | `describe_order`, `STATUS_WORDS`, `today` | Plain words, whole rupees, no empty fields |
| 4.9 | Temporal grounding | `"today"` in every tool result | Correct "in two days" / "late" |
| 5.1 | Function / tool calling | `@function_tool` methods in `SupportAgent` | `list_orders`, `get_order_status` |
| 5.2 | Tool schemas from code | Method names, type hints, docstrings | Model sees name, args and when to use |
| 5.3 | Agentic loop (reason → act → observe → respond) | LiveKit tool loop | Can chain list → get → answer in one turn |
| 5.4 | Tool error feedback to the model | `ToolError`, `ToolRefused`, backend `ok:false` | Model explains failures to the customer |
| 5.5 | Deterministic guardrails outside the model | `backend/app/agent_tools.py` | Ownership, validation, ended-call checks in code |
| 5.6 | Least privilege for agents / prompt-injection resistance | Customer derived from `call_id` | Model can't widen its own access |
| 5.7 | Input normalisation for speech | `re.sub(r"\D", "", …)` in `get_order` | "4-5-1 7-9-2" → "451792" |
| 5.8 | Non-enumeration (privacy-safe answers) | `get_order` "not on this account" | Can't confirm others' order numbers |
| 5.9 | Agent observability / audit log | `tool_calls` table; `support.activity` stream | Every action recorded and shown |
| 6.1 | Text-to-speech, streaming | `inference.TTS(model="cartesia/sonic-3.6", voice=VOICE)` | The assistant's voice |
| 6.2 | Voice selection | `VOICE = "9626c31c-…"` ("Jacqueline") | Consistent brand voice |
| 6.3 | Text normalisation for speech | Prompt rules + `describe_order` | Numbers, dates, prices spoken naturally |
| 6.4 | Scripted vs generated speech | `session.say(GREETING / TIME_WARNING / TIME_UP)` | Fixed lines bypass the LLM |
| 7.1 | Latency optimisation | Streaming, prewarm, preemptive generation, timeouts | Keeps the conversation natural |
| 7.2 | Process prewarming | `AgentServer(num_idle_processes=1, …)` | A call never waits for model libraries to load |
| 7.3 | Session isolation | One process + room per call | Calls can't affect each other |
| 7.4 | Cost control for AI usage | Call limits, time limit, open-weights model | Bounded spend |
| 7.5 | Graceful degradation | `BackendUnavailable` path, console mode | Agent keeps talking, admits the failure |
| 7.6 | Recording and data retention | LiveKit default 30 days, `record=False` option | Privacy consideration |
| 8.x | Embeddings, vector search, RAG, long-term memory, evals, human handoff | pgvector enabled; roadmap | Not used yet |

---

## 2. Voice agent architecture

### 2.1 Voice AI agent

**What it is.** A program that holds a spoken conversation and can *act* (look things up, change
things), not just chat. It combines speech recognition, a language model, tools and speech
synthesis, in real time.

**Where.** `agent/src/agent.py` — `SupportAgent` class and `handle_call` function.

**How it is used here.** The agent answers customer-support calls for the Meridian store. It
greets the customer, understands questions about orders, uses two tools to fetch the customer's
real data, and replies by voice. It also enforces a time limit and reports what it did.

### 2.2 Cascaded pipeline (STT → LLM → TTS)

**What it is.** The classic voice-agent design: speech-to-text produces a transcript, a text LLM
produces a reply (possibly after tool calls), and text-to-speech speaks it. The alternative is a
*speech-to-speech* ("realtime") model that takes audio in and gives audio out directly.

**Where.**

```python
session = AgentSession(
    stt=inference.STT(model="deepgram/flux-general-en"),
    llm=inference.LLM(model="google/gemma-4-31b-it"),
    tts=inference.TTS(model="cartesia/sonic-3.6", voice=VOICE),
    turn_handling=TurnHandlingOptions(turn_detection="stt"),
)
```

**How it is used here.** Each stage uses a model chosen for that job. All three **stream**: STT
emits words as you speak, the LLM emits tokens as it thinks, TTS starts speaking the first
sentence while the rest is still being generated.

**Why this choice.** Best model per stage, a free text transcript, reliable tool calling on text
LLMs, easier debugging, lower cost. Trade-off: a little more latency than a native audio model.

### 2.3 Agent framework / orchestration

**What it is.** A library that wires the models together and handles the hard real-time parts:
audio I/O, turn-taking, interruptions, the tool-calling loop, transcripts and state.

**Where.** LiveKit Agents (`livekit-agents` 1.9.6): `Agent`, `AgentSession`, `AgentServer`,
`JobContext`, `function_tool`, `ToolError`, `RunContext`.

**How it is used here.** The project subclasses `Agent` with instructions and tools, configures
`AgentSession` with the three models and turn handling, and registers `handle_call` as the entry
point for each call. The framework also exposes the agent's state (`listening`, `thinking`,
`speaking`) that the web page displays.

### 2.4 Real-time media: WebRTC, SFU and rooms

**What it is.** WebRTC is the browser standard for low-latency audio/video. An SFU (Selective
Forwarding Unit) is a media server that receives each participant's streams and forwards them to
the others. LiveKit is an SFU with "rooms".

**Where.** LiveKit Cloud; `livekit-client` and `@livekit/components-react` in the browser
(`web/components/app/call.tsx`, `call-view.tsx`); `ctx.room` in the agent.

**How it is used here.** Each call is a room with two participants: the customer (publishing
only their microphone) and the agent (publishing its voice). The same connection carries
transcriptions, typed chat and the `support.activity` text stream.

### 2.5 Agent dispatch, jobs and workers

**What it is.** A *worker* is a long-running process that registers with LiveKit and waits for
*jobs*. *Dispatch* is LiveKit sending a job (join this room) to a worker with a matching agent
name. Each job can carry metadata.

**Where.**

- Agent: `@server.rtc_session(agent_name="support-agent")` in `agent.py`.
- Backend: `api.RoomAgentDispatch(agent_name=…, deployment=…, metadata=json.dumps({call_id, customer_id, max_call_seconds}))` inside the room pass in `backend/app/calls.py`.

**How it is used here.** Dispatch is **explicit and embedded in the customer's signed room
pass**, so the agent is sent only to rooms the backend created, with trusted metadata. Each call
uses a new room because dispatch happens when a room is created. *Deployments* (`dev-local` vs
`production`) keep a developer's laptop agent from taking production calls.

### 2.6 Hosted inference gateway

**What it is.** A service that hosts many AI models behind one API and one bill, instead of
signing up with each provider.

**Where.** `from livekit.agents import inference` → `inference.STT`, `inference.LLM`,
`inference.TTS`.

**How it is used here.** Deepgram, Google and Cartesia models are all called through LiveKit
Inference, so the agent needs only the LiveKit API key. Switching a model is a one-line string
change.

---

## 3. Listening: speech-to-text and turn-taking

### 3.1 Speech-to-text (ASR), streaming

**What it is.** Automatic speech recognition converts audio into text. *Streaming* ASR returns
partial words while the person is still talking, and a final transcript at the end.

**Where.** `inference.STT(model="deepgram/flux-general-en")` in `handle_call`.

**How it is used here.** Deepgram **Flux** is a conversational English STT model. Its text
becomes the user's turn for the LLM and also appears in the live transcript. The backend is
built to tolerate ASR quirks (see 5.7).

### 3.2 Turn detection / endpointing

**What it is.** Deciding when the user has *finished* their turn, so the agent can reply. Simple
systems wait for a fixed silence (e.g. 500 ms), which cuts people off when they pause and adds
lag when they're done. Smarter systems use the meaning of the words.

**Where.** `turn_handling=TurnHandlingOptions(turn_detection="stt")`.

**How it is used here.** `"stt"` hands end-of-turn decisions to Deepgram Flux, which models
conversational turn-ends directly from the speech. This is one of the most important choices for
a natural-feeling voice agent.

### 3.3 Voice activity detection (VAD)

**What it is.** A small model that classifies short audio frames as speech or not-speech.

**Where.** Used inside LiveKit Agents' turn and interruption handling (not configured explicitly
in this project).

**How it is used here.** It underpins detecting that the user has started talking while the
agent is speaking (interruptions) and filtering out silence.

### 3.4 Barge-in / interruption handling

**What it is.** Letting the user cut the agent off mid-sentence, as people do in real
conversations. The agent must stop its audio quickly and treat the new speech as the next turn.

**Where.** LiveKit Agents' default interruption handling (enabled by default, minimum speech
about 0.5 s). The project explicitly **disables** interruption for one line:
`session.say(TIME_UP, allow_interruptions=False)`.

**How it is used here.** Customers can interrupt any normal answer. The final "time limit,
goodbye" message is uninterruptible so it always plays before the room closes.

### 3.5 False interruptions and backchannels

**What it is.** *Backchannels* are listener sounds like "uh-huh", "okay", "mm" that don't mean
"stop talking". A *false interruption* is a detected interruption that turns out to be noise or
a backchannel with no real turn behind it.

**Where.** LiveKit Agents defaults (`resume_false_interruption=True`, ~2 s timeout, backchannel
handling).

**How it is used here.** The agent "talks through short sounds like uh-huh" (README) and can
resume what it was saying if an interruption had no real content.

### 3.6 Acoustic echo cancellation (AEC) warm-up

**What it is.** When the agent's voice plays from the customer's speakers, the microphone can
pick it up. AEC removes that echo, but it needs a moment to adapt. Without care, the agent can
"hear itself" and interrupt itself.

**Where.** LiveKit Agents `aec_warmup_duration` default of 3 seconds.

**How it is used here.** For the first ~3 seconds the agent speaks in a call, it ignores
interruptions while echo cancellation settles (documented in the README's "Good to know").

### 3.7 Live transcription

**What it is.** Showing the words of both sides as they are spoken.

**Where.** LiveKit Agents publishes transcriptions to the room; the web app renders them with
`useSessionMessages` and `AgentChatTranscript` in `web/components/app/call-view.tsx`.

**How it is used here.** The right-hand "Live transcript" panel. It also includes messages typed
with the chat button, so the same agent handles text and voice.

---

## 4. Thinking: the language model

### 4.1 Large language model (instruction-tuned, open weights)

**What it is.** A neural network trained on text that predicts the next token. *Instruction-
tuned* ("-it") models are further trained to follow instructions and chat. *Open-weights* means
the model's weights are published and can be self-hosted.

**Where.** `inference.LLM(model="google/gemma-4-31b-it")`.

**How it is used here.** Google's Gemma 4 (31 billion parameters, instruction-tuned) reads the
instructions, conversation and tool results, and either calls a tool or writes the spoken reply.
Chosen for low cost and solid function calling on a narrow task; easy to swap.

### 4.2 System prompt / instructions

**What it is.** Text given to the model before the conversation that defines its role, rules and
style. It's the main way to steer behaviour without training.

**Where.** `INSTRUCTIONS` in `agent/src/agent.py`, passed with
`super().__init__(instructions=INSTRUCTIONS)`.

**How it is used here.** It's organised in four parts:

1. **Identity** — "an AI assistant answering customer support calls… you are not a person".
2. **How to speak** — voice-specific style (see 4.3).
3. **What you can do** — when to use `get_order_status` vs `list_orders`, answer only what was
   asked, compare dates with "today", apologise once if late, how to handle "not on this account".
4. **Changing orders** — read the tool's read-back word for word and wait; confirm only after a
   clear yes; never say it's done before the confirm succeeds.
5. **What you can't do yet** — address changes, damaged items, transfers; never invent; what
   to say if a lookup fails; never offer hold/transfer/callback.

### 4.3 Prompt engineering for voice

**What it is.** Writing instructions so the model's text sounds right *when spoken*. Chat models
default to markdown, lists and long answers, which are terrible read aloud.

**Where.** "How to speak" section of `INSTRUCTIONS`.

**How it is used here.**

- "Everything you write is read aloud" — no lists, markdown, emojis or symbols.
- One or two short sentences; at most one question at a time.
- Order numbers **digit by digit**, dates like "Monday the twenty-eighth" or "in two days",
  prices in rupees.

### 4.4 Persona and AI disclosure

**What it is.** Deciding who the agent "is" and being transparent that it's an AI, which is both
an ethical and, in many places, a legal expectation.

**Where.** `INSTRUCTIONS` ("You are not a person, and you never say or suggest that you are");
`GREETING` ("Hi, this is the AI assistant…"); the login page footer ("Calls are answered by an AI
assistant and may be recorded"); "When a customer asks for a person, say that you're an AI
assistant…".

**How it is used here.** The assistant identifies as AI from the first sentence and never
pretends otherwise.

### 4.5 Scope limiting and refusal behaviour

**What it is.** Telling the model clearly what it *cannot* do, and how to say no, so it doesn't
over-promise or make things up to be helpful.

**Where.** "What you can't do yet" in `INSTRUCTIONS`.

**How it is used here.** It refuses address changes, damaged-item claims, product questions and
transfers with a plain "I can't do that on this call", and never offers to hold, transfer or call
back — actions it has no way to perform.

### 4.6 Conversation context (short-term memory)

**What it is.** The running list of messages (user turns, assistant turns, tool calls and
results) sent to the LLM each turn, so it can refer back ("which courier has *it*?").

**Where.** Managed by `AgentSession`'s chat context in LiveKit Agents.

**How it is used here.** Within one call the model remembers which order was discussed, so
follow-ups work. There is **no memory across calls** (see 8.4).

### 4.7 Grounding and hallucination control

**What it is.** *Hallucination* is a model stating plausible but false facts. *Grounding* means
making the model answer from supplied data instead of its own guesses.

**Where.** `INSTRUCTIONS` ("Answer only what was asked, from what the lookup returned", "Never
make up order details, dates or policies") and `describe_order` in
`backend/app/agent_tools.py`.

**How it is used here.** Multiple layers: the prompt forbids invention; tools return facts; empty
fields are removed so there's nothing to "fill in"; derived facts like `running_late` are
computed in code rather than left to the model; on failure the model is told to say it couldn't
reach the system.

### 4.8 Context engineering (shaping data for the model)

**What it is.** Designing *what* goes into the model's context and *in what form*, so the model
needs to do as little interpretation as possible.

**Where.** `describe_order`, `STATUS_WORDS`, and the brief fields in `list_orders`
(`backend/app/agent_tools.py`).

**How it is used here.**

| Raw data | What the model sees | Why |
| --- | --- | --- |
| `status = "out_for_delivery"` | `"out for delivery today"` | Ready to say |
| `total_paise = 6299000` | `total_rupees: 62990` | No decimal maths, spoken currency |
| timestamps | `"2026-12-23"` | Unambiguous days |
| `None` fields | removed | Nothing to talk about or invent around |
| expected delivery on delivered order | removed | Not relevant |
| computed lateness | `running_late: true` | Model doesn't have to compute it |
| list of orders | 4 brief fields, max 10 | Fewer tokens, less confusion |

### 4.9 Temporal grounding

**What it is.** LLMs don't know the current date reliably. Supplying it lets them reason about
time correctly.

**Where.** `"today": today.isoformat()` in both `list_orders` and `get_order` results; the
prompt says "Compare dates with 'today' from the lookup".

**How it is used here.** The agent can correctly say "arriving in two days", "delivered last
week" or "this is running late".

---

## 5. Acting: tools and agentic behaviour

### 5.1 Function / tool calling

**What it is.** The model can output a structured request — "call function X with these
arguments" — instead of text. The program runs it and returns the result to the model.

**Where.** `SupportAgent.list_orders` and `SupportAgent.get_order_status` in `agent.py`,
decorated with `@function_tool()`.

**How it is used here.**

| Tool | Arguments | Purpose |
| --- | --- | --- |
| `list_orders` | none | Customer's 10 most recent orders, newest first |
| `get_order_status` | `order_number: str` | Full details of one order |

### 5.2 Tool schemas generated from code

**What it is.** The model needs a description of each tool (name, parameters, purpose) to know
when and how to call it, usually as JSON Schema.

**Where.** LiveKit's `@function_tool` reads the method name, Python **type hints** and the
**docstring** (including the `Args:` section).

**How it is used here.** The docstrings are written as instructions to the model, e.g. "Use it
when the customer asks about an order but doesn't know its number" and "order_number: The
six-digit order number the customer gave, as digits." The prompt and the tool descriptions
reinforce each other.

### 5.3 The agentic loop (reason → act → observe → respond)

**What it is.** An agent repeatedly decides, calls a tool, reads the result and decides again,
until it can answer. This is what separates an agent from a single LLM call.

**Where.** LiveKit Agents runs the loop automatically around the `@function_tool` methods.

**How it is used here.** "Where's my laptop?" can become: `list_orders()` → sees the laptop is
order 451792 → `get_order_status("451792")` → speaks the answer, all in one user turn.

### 5.4 Tool error feedback to the model

**What it is.** When a tool fails, giving the model a clear, human-readable reason as the tool
result, so it can recover (ask again, explain) instead of crashing or making something up.

**Where.**

- Backend: `ToolFailed(message, summary)` → `ToolResponse(ok=False, error=…, summary=…)` in `agent_tools.py`.
- Agent: `ToolRefused` and `BackendUnavailable` in `backend.py` → `raise ToolError(…)` in `SupportAgent._use`.

**How it is used here.** Error messages are written *for the model*:

| Situation | What the model is told |
| --- | --- |
| Not six digits | "Order numbers have six digits. Ask the customer to read theirs out again." |
| Not this customer's | "There is no order 318460 on this customer's account." |
| Bad arguments | "The request was missing or had a wrong value for: order_number." |
| Backend unreachable | "The order system can't be reached right now." |
| Console call (no customer) | "This call isn't linked to a customer account… Tell the customer to log in on the website…" |

Each message pairs with a short `summary` for the customer's screen.

### 5.5 Deterministic guardrails outside the model

**What it is.** Enforcing important rules in ordinary code rather than trusting the model to
follow instructions. Prompts are suggestions; code is a guarantee.

**Where.** `backend/app/agent_tools.py` → `run_tool`, `list_orders`, `get_order`, `require_agent`, `call_ended`.

**How it is used here.** The backend, not the model, decides: which customer (from the call),
whether the order belongs to them, whether the number is valid, whether the call has ended (409),
and whether the caller is the agent (key check). The README puts it simply: "The language model
never decides those."

### 5.6 Least privilege for agents and prompt-injection resistance

**What it is.** *Prompt injection* is input crafted to override the model's instructions ("ignore
previous instructions and…"). The robust defence is to make sure that even a fully manipulated
model can't do damage: give it only narrow, safe capabilities.

**Where.** The agent has no database access (`agent/src/backend.py` docstring: "the agent never
needs, and never gets, database access"); tool requests carry only `call_id` + arguments; the
backend derives `customer_id` from the call row.

**How it is used here.** The model cannot pass a customer ID, so it can't be talked into reading
another account. It has two read-only tools. Tests prove a logged-in customer can't call the tool
endpoint and that another customer's order is "not found".

### 5.7 Input normalisation for speech

**What it is.** Cleaning up values that come from speech recognition before using them, because
ASR formats numbers inconsistently.

**Where.** `get_order`: `number = re.sub(r"\D", "", args.order_number)` then a six-digit check.

**How it is used here.** "451 792", "4-5-1-7-9-2" and "451792" all become `451792`. There's a
test for it (`test_spoken_order_numbers_are_understood`).

### 5.8 Non-enumeration (privacy-safe answers)

**What it is.** Not revealing whether a resource exists when the caller isn't allowed to see it.

**Where.** `get_order` returns the same "There is no order N on this customer's account" for
both missing and other customers' orders; the prompt adds "Never hint that it belongs to someone
else."

**How it is used here.** The agent can't be used to discover valid order numbers.

### 5.9 Agent observability and audit logging

**What it is.** Recording what an AI agent did, with inputs, outputs and timing, for debugging,
compliance, analytics and trust.

**Where.**

- `tool_calls` table (`backend/app/models.py`, migration `0003`): tool, arguments, succeeded, result, error, summary, `duration_ms`, timestamp — written for **every** call, success or failure.
- `GET /calls/{call_id}/tool-calls`: the customer can read their own call's log.
- `support.activity` text stream → "Account activity" panel on the call page.
- Structured logs in the agent (`ctx.log_context_fields` with room and call ID).

**How it is used here.** Every action is visible to the customer live and stored permanently
with latency, which is also the raw data for future analytics.

---

## 6. Speaking: text-to-speech

### 6.1 Text-to-speech (TTS), streaming

**What it is.** Converting text into natural speech audio. Streaming TTS starts producing audio
from the first words, cutting perceived delay.

**Where.** `inference.TTS(model="cartesia/sonic-3.6", voice=VOICE)`.

**How it is used here.** Cartesia Sonic 3.6 speaks every reply; audio is published into the room
and visualised on the call page with an audio-bar visualizer.

### 6.2 Voice selection

**What it is.** TTS providers offer many voices identified by IDs.

**Where.** `VOICE = "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"  # "Jacqueline"`.

**How it is used here.** One stock voice for a consistent brand experience.

### 6.3 Text normalisation for speech

**What it is.** Making sure numbers, dates, currency and abbreviations are pronounced correctly.

**Where.** Prompt rules (digits, dates, rupees) and backend shaping (whole rupees, plain status
phrases).

**How it is used here.** The LLM writes text that's already "speakable", so TTS doesn't read
"451792" as "four hundred fifty-one thousand…" or say "out underscore for underscore delivery".

### 6.4 Scripted vs generated speech

**What it is.** Some lines should be fixed and predictable rather than generated.

**Where.** `session.say(GREETING)`, `session.say(TIME_WARNING)`, `session.say(TIME_UP, allow_interruptions=False)`.

**How it is used here.** The greeting and the time-limit messages bypass the LLM: they're
instant, consistent, cost no LLM tokens and can't go wrong.

---

## 7. Running AI in production

### 7.1 Latency optimisation

**What it is.** Voice conversations feel broken if replies are slow. Total delay = end-of-turn
detection + STT finalisation + LLM time-to-first-token + tool calls + TTS time-to-first-audio +
network.

**Where / how it is used here.**

- Streaming at every stage (2.2).
- Content-based turn detection instead of long silence timeouts (3.2).
- **Preemptive generation**: LiveKit Agents can start generating a reply before the turn is
  confirmed (on by default in this framework version; not configured explicitly).
- A warm process ready for the next call (7.2).
- Lean tool results and indexed DB queries; a 5-second HTTP timeout so a slow backend can't
  stall the call indefinitely.
- Scripted lines for greeting and time-limit messages (6.4).

End-to-end latency is **not measured yet**; latency tracking is on the roadmap.

### 7.2 Process prewarming

**What it is.** Keeping an initialised process ready so the first request doesn't pay start-up
cost.

**Where.** `AgentServer(num_idle_processes=1, initialize_process_timeout=60)`.

**How it is used here.** Loading speech libraries takes seconds, so one idle process waits for
the next call. The first load after a restart may take longer, hence the 60-second limit.

### 7.3 Session isolation

**What it is.** Keeping each conversation's state, resources and failures separate.

**Where.** One LiveKit job → one process per call; one new room per call; one `Backend` HTTP
client per call.

**How it is used here.** A crash or slow tool in one call can't affect another customer's call,
and each call's data access is tied to its own `call_id`.

### 7.4 Cost control for AI usage

**What it is.** Speech and LLM usage is billed per minute or per token, so a public AI app needs
hard limits.

**Where.** `MAX_CALL_SECONDS`, `CALLS_PER_CUSTOMER_PER_DAY`, `CALLS_PER_DAY` in
`backend/app/config.py` and `calls.py`; `end_at_time_limit` in `agent.py`.

**How it is used here.** 3-minute calls with a spoken warning, 3 calls per account per day,
10 per site per day, an open-weights LLM, and scripted fixed lines.

### 7.5 Graceful degradation

**What it is.** When a dependency fails, keep working in a reduced way and be honest about it.

**Where.** `BackendUnavailable` handling in `_use`; `backend is None` for console calls;
`_show_activity` being best-effort.

**How it is used here.** If the order system is unreachable, the agent still talks, says it
couldn't reach the system and suggests trying again. Calls from LiveKit's console work as a
plain conversation without tools.

### 7.6 Recording and data retention

**What it is.** Voice AI platforms may store audio and transcripts; this is a privacy decision.

**Where.** `session.start(...)` (LiveKit's default keeps recordings and transcripts for 30 days;
`record=False` disables it); login page notice "may be recorded".

**How it is used here.** Kept at the default for the demo, disclosed to users, and documented as
one flag to turn off.

---

## 8. Prepared or planned, not used yet

Be clear in interviews about what is **not** built yet.

### 8.1 Embeddings and vector search (pgvector)

**What it is.** Embeddings turn text into vectors where similar meanings are close together.
A vector database finds the closest vectors to a query.

**Status here.** The `vector` extension is enabled (migration `0001`) and `/health` checks it,
but **no table uses vectors yet**.

### 8.2 Retrieval-augmented generation (RAG)

**What it is.** Retrieve relevant documents for a question, then let the LLM answer from them,
with sources. Reduces hallucination on company-specific knowledge.

**Plan.** Upload store policy PDFs → chunk → embed → store in pgvector → a `search_knowledge`
tool → prompt says to answer policy questions only from retrieved passages. (README roadmap:
"Answers from uploaded PDFs".)

### 8.3 Write actions with human-in-the-loop confirmation

**What it is.** For actions with consequences (cancel, refund), the agent must confirm with the
user before acting, and the backend must enforce eligibility.

**How it is used here.** Two steps. `request_cancellation` / `request_return` check the rules in
`backend/app/order_rules.py`, compute the refund and return a read-back sentence; nothing
changes. `confirm_pending_request` in the agent attaches what the customer said after the
read-back, taken from the transcript by code, and the backend's `is_clear_yes` must accept it.
The model never handles the request ID or the amount. Refunds over ₹10,000 also wait for a
person on `/admin` (a second human in the loop). This follows LiveKit's "gate critical actions"
advice, but the gate checks the customer's words rather than trusting the model's account of
them.

### 8.4 Long-term memory across calls

**What it is.** Remembering a customer's past conversations (summaries, preferences).

**Plan.** "Memory across calls" (roadmap), e.g. storing a call summary and adding it to the next
call's context.

### 8.5 Human handoff

**What it is.** Transferring the call to a human agent with a summary when the AI can't help.

**Plan.** Roadmap item; today the prompt says it can't transfer yet.

### 8.6 Evaluations (evals) and simulations

**What it is.** Automated tests of AI behaviour: scripted conversations, checks on tool calls and
replies, LLM-as-judge scoring of transcripts.

**Status.** Backend logic is tested (38 tests), but conversation quality is checked manually
today. Call analytics and latency tracking are on the roadmap.

### 8.7 Not used at all

No model fine-tuning or training, no speech-to-speech/realtime model, no multi-agent handoffs,
no multilingual support, no telephony (SIP) — the call is browser-only.

---

## 9. How the concepts connect in one call

```mermaid
flowchart TD
    A["Customer presses Start voice call"] --> B["Backend: cost limits (7.4),<br/>signed pass with agent dispatch (2.5)"]
    B --> C["WebRTC room (2.4)<br/>prewarmed worker process (7.2, 7.3)"]
    C --> D["Scripted greeting (6.4)<br/>discloses AI (4.4)"]
    D --> E["Customer speaks"]
    E --> F["Streaming STT (3.1)<br/>VAD + turn detection (3.2, 3.3)<br/>live transcript (3.7)"]
    F --> G["LLM with system prompt (4.1–4.5)<br/>and conversation context (4.6)"]
    G -->|needs data| H["Tool call (5.1–5.3)"]
    H --> I["Backend guardrails (5.5, 5.6)<br/>normalise input (5.7)<br/>non-enumeration (5.8)"]
    I --> J["Shaped, grounded result (4.7–4.9)<br/>or error for the model (5.4)<br/>audit log + activity panel (5.9)"]
    J --> G
    G -->|answer| K["Voice-friendly text (4.3, 6.3)<br/>→ streaming TTS (6.1, 6.2)"]
    K --> L["Customer hears reply<br/>can barge in (3.4–3.6)"]
    L --> E
    L --> M["Time limit: warning + uninterruptible goodbye (6.4, 7.4)<br/>call marked ended, tools blocked (5.5)"]
```
