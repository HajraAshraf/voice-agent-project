# Recording the demo

A plan for a 4–5 minute screen recording of the live site,
[vaani-voice-support.vercel.app](https://vaani-voice-support.vercel.app). It shows every
feature in two calls as Priya, plus an optional third as Rahul for the admin queue.

## Know the limits first

The hosted demo is capped, and the caps also apply to you:

| Limit | Value | What it means for recording |
| --- | --- | --- |
| Call length | 3 minutes | The agent warns at 2:30 and hangs up at 3:00. Keep each call tight. |
| Calls per account per day | 3 | Priya gets 3 takes. Rahul and Aisha have their own 3 each. |
| Calls for the whole site per day | 10 | Rehearsals count. Counts reset at 00:00 UTC (5:30 am IST). |

So **rehearse locally, record on the live site.** Locally you can raise the caps in `.env`
(`MAX_CALL_SECONDS=600`, `CALLS_PER_CUSTOMER_PER_DAY=50`, `CALLS_PER_DAY=100`), or use the Agent
console link `lk agent dev` prints, which has no time limit.

## Before you hit record

1. Open `https://vaani-voice-support.vercel.app/api/health` a few minutes before. It should
   show `"status": "ok"`. If it takes a minute, the backend was asleep; now it's awake.
2. Sign in as each account you'll use and press **Reset demo orders**, so earbuds are
   cancellable and old refunds are gone. If a previous rehearsal left memory notes you don't
   want, press **Forget my past calls** too.
3. Browser: one window, no other tabs, bookmarks bar hidden (Cmd+Shift+B), zoom 110–125% so text
   reads on video. Pick light or dark theme and keep it.
4. Mac: turn on Do Not Disturb, quit Slack/mail, hide the Dock if it overlaps.
5. Audio: with Loom's **Current Tab** mode (below), the agent's voice is recorded straight from
   the tab, so **wear headphones** if you have them; that keeps the agent from hearing itself.
   Speak a little slower than usual and pause after each answer.
6. Allow the microphone for the site in the browser before recording, so the permission prompt
   isn't in the video.

## Recording with Loom (Chrome extension)

1. Open the site in the Chrome tab you'll record. Sign in, and press **Start voice call** once
   beforehand (as Aisha, see the sound check below) so Chrome already has microphone permission.
2. Click the Loom icon → **Screen only** (or **Screen and camera** for the face bubble) →
   choose **Current Tab**, not Full Screen or Window. Only Current Tab records the tab's sound,
   which is the agent's voice.
3. Microphone: pick the same mic the call uses. Turn on **Record tab audio** (the switch under
   the source picker, if shown).
4. Press **Start recording**, wait for the 3-second countdown, then start talking.
5. Use Loom's **pause** button for anything you don't want on screen (pasting the admin key),
   and **stop** at the end of each part. Make **one Loom video per call**. That keeps each video
   short, and you can redo one without the rest.
6. Afterwards, trim the start and end in Loom's editor and rename each video.

The Loom free plan has a length cap per video (it has been 5 minutes) and a cap on the number of
videos. Each part of the script below is under 3 minutes, so it fits either way.

### Sound check first: a short call as Aisha

Aisha has her own 3 calls a day, so testing with her doesn't take any of Priya's or Rahul's.
Record a Loom of a 30-second call: say "Can I return my induction cooktop?" The agent refuses,
because the 30 days are up. Stop, play the Loom back, and check that:

- you can hear **both** your voice and the agent's;
- the live transcript and **Account activity** are readable;
- the agent's voice isn't doubled or echoing.

If the agent is silent in the Loom, re-pick **Current Tab** and turn tab audio on. If the page
shows a **Play the assistant's voice** button, click it. If the sound check is good, keep it:
it's a clip showing a refusal.

## Other ways to record on this Mac

**Built-in screen recording.** Press **Cmd+Shift+5** → *Record Selected Portion* (drag
over the browser window) → **Options** → Microphone: *MacBook Microphone* → **Record**. Stop
from the menu bar button. The file lands on the Desktop as a `.mov`.

macOS's own recorder doesn't capture the computer's sound directly, so the agent's voice is
picked up through the microphone from the speakers. That's fine for a demo. For cleaner audio, use
**[OBS Studio](https://obsproject.com)** (free): add a *macOS Screen Capture* source (it includes
system audio) plus a *Mic/Aux* source, and record to `.mp4`.

Record each part as a separate clip; it's easier to retake one bit than the whole thing. Trim and
join in QuickTime (Edit → Trim, then drag clips together) or iMovie.

## The script

### 1. Intro, about 20 seconds (no call)

On the login page.

> "This is a voice support agent for an online store. Customers sign in, press call, and talk to
> it. It looks up their orders, answers policy questions from the store's PDFs, and can cancel an
> order or book a return, but only after the customer clearly says yes."

Click **Priya Sharma** → **Sign in**. Pause on the home page and point at her three orders:
earbuds (not shipped), laptop (shipped), water bottles (delivered).

### 2. Call 1 as Priya, under 2:30

Press **Start voice call**. Let the agent finish its greeting (it ignores you for the first
3 seconds). Say, one at a time:

| You say | What to point out on screen |
| --- | --- |
| "Where's my laptop?" | The lookup appears under **Account activity**: shipped, Blue Dart. |
| "What about order 318460?" | That's Rahul's order. The agent says it can't find it on her account: it only sees her own orders. |
| "How long do refunds take to reach my card?" | Answered from the payments PDF; the agent names the policy it used. |
| "Cancel my earbuds." | The agent reads the change back word for word with the refund amount. Under **Account activity**, the request shows in amber, waiting for your answer. |
| "Yes, go ahead." | The request is confirmed. |

Say "That's all, thanks" and end the call. Back on the home page, show the earbuds now
**cancelled** with the ₹1,499 refund, and the memory note for this call.

If you have time left in the call, add "Cancel my laptop" (refused: already shipped).

### 3. Call 2 as Priya, under 1 minute

Press **Start voice call** again.

| You say | What to point out |
| --- | --- |
| (just listen) | It greets her by name and mentions the earbuds: memory across calls. |
| "What's your policy on lost luggage?" | Not in any policy, so it says it doesn't know instead of guessing. |

End the call.

### 4. Optional: the admin queue as Rahul, about 1 minute

Sign out, sign in as **Rahul Verma**, start a call, and say "Return my headphones, they hurt my
ears", then "Yes". The refund is ₹26,990, over ₹10,000, so the agent says a person will review it.
Open `/admin`, enter the admin key (Render → backend service → Environment → `ADMIN_API_KEY`;
**don't show the key on screen**, pause recording while you paste it), and show the refund waiting
with the exact words he said yes with.

### 5. Close, about 15 seconds

> "Every rule here, who owns an order, what can be cancelled, how much is refunded, is checked
> in the backend, not left to the language model. The model can only ask for a change; the
> customer's own yes makes it happen."

Optionally show the GitHub repo or the architecture diagram from `docs/01-ARCHITECTURE.md`.

## After recording

Sign in as each account you used and press **Reset demo orders** (and **Forget my past calls**),
so the live demo is clean for the next visitor.

## If something goes wrong

| Problem | Fix |
| --- | --- |
| "Demo call limit reached" | You've used the day's calls. Wait for 00:00 UTC, or record locally with the caps raised. |
| Sign-in spins for a while | The backend is waking up on Render. Wait a minute; it retries. |
| Agent doesn't join | Check the agent is running on the LiveKit Cloud dashboard, under Agents. |
| Agent talks over you or cuts out | Lower the speaker volume, move closer to the mic, pause after it finishes. |
| Agent mishears an order number | Say it in pairs, "forty-five, seventeen, ninety-two", or use the item name ("my laptop"). |
