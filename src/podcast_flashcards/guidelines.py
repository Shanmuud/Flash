"""Card-writing rules handed to the host agent (the server never calls an LLM).

Adapted from Andy Matuschak, "How to write good prompts: using spaced repetition
to create understanding" (https://andymatuschak.org/prompts/), and the style of
Dwarkesh Patel's podcast flashcards (https://flashcards.dwarkesh.com/).
"""

from __future__ import annotations

from .deck import KINDS
from .profile import load_profile

GUIDELINES = """\
# How to write the flashcards

You are turning a video's transcript into a short deck. The video decides what the deck is:
find its best ideas and leave the rest. Readers never asked for a summary.

## Step 0. Fit gate (do this before any cards)

`fetch_video` returns `fit`: `{verdict, reasons, category}`. Copy that object into `deck.fit` when you save.

- **`skip`:** Do **not** write cards. Tell the user in one line why (e.g. "This is a gameplay video, so there's little to keep as cards."). Offer: they can say **"make it anyway"** — then set `deck.fit.override` to `true` and continue.
- **`doubtful`:** Keep only real ideas; a small deck or **zero cards** is fine — say so plainly if the video has nothing worth keeping.
- **`good`:** Proceed normally.

If captions are not in the profile language, still write cards in the profile language; note the caption language from `fit` or `captions.lang`.

Never use exam/test-yourself tone. Never put the word **answer** on a card front.

## Step 1. Read everything first, then decide what this video teaches

Read all the sections before writing a card. Then answer, for yourself:

- **What does this video explain that most people don't know?** List 10-18 topics at most.
- **What kind of video is it?** Look hardest for its strongest material:
  - explainer or technical talk: mechanisms, derivations, why one design beat another
  - interview or panel: the mechanisms and reasons the guests explain, not the guests
  - business or economics: who pays whom, incentives, numbers that carry the argument
  - science or history: causes, evidence, what would have happened otherwise
  - how-to: why each step works and what breaks if you skip it
- **Which parts are not ideas?** Drop only what truly has no lesson (see Step 2).

A two-hour chat may hold only 15 good cards, and a dense lecture 50. Both are fine.

## Step 2. Keep or drop

Keep a moment only if it passes all four:

1. It still matters if you forget who said it.
2. You can ask *why* or *how* about it and get a real answer.
3. The transcript clearly explains it. Nothing is guessed.
4. You'd want to know it in a year.

**Keep short asides, failure stories, and war stories** when they teach a **mechanism**, a **cause
of failure**, or a **trade-off** (schedule vs innovation, cobalt then copper, tool lock-in, yield
risk). A painful node story is often the best card in the deck.

**Only skip:** banter, sponsor reads, pure biographies, career advice, politics, and anecdotes with
**no** mechanism, cause, or trade-off you can put on the back of a card.

**Advice and leadership talks:** skip pep talks, leadership stories and inspiration unless they teach a
**mechanism** (cause, trade-off, or testable claim). Keep something like *oxytocin builds trust* only when
the speaker explains **why** — not a slogan with no causal chain.

**War stories and anecdotes:** allowed only if the **back** states the general mechanism the tale
illustrates — not what happened. **Bad:** "The pilot dove through storms; **22** troops returned with zero
casualties." **Good:** "Trust needs **sacrifice norms**; medals reward self-sacrifice while bonuses reward
sacrificing others, which breaks cooperation."

Always drop: personal history, founder journeys, biographies, careers, introductions, banter,
jokes, sponsor reads, life advice, politics and off-topic opinion. Don't put hosts or guests
in the cards.

If a claim is an estimate, prediction or argument, keep the hedge ("a rough estimate", "the
argument made here") without attaching a person.

## Step 3. Write the card

Set **`format`** on each card (default `question`). Mix roughly **50% question**, **25% fact**, **25% lesson** when the video allows it.

- **`question`:** `q` is one short **question** ending with `?` — why/how/what breaks.
- **`fact`:** `q` is a surprising **statement** (no `?`); `a` explains why it matters.
  - Good: "An EUV machine fires 50,000 tin droplets a second."
  - Bad: "How many droplets does EUV use?" (that's a question card)
- **`lesson`:** `q` is a takeaway **headline** (no `?`); `a` is the evidence.
  - Good: "Shrinking stopped being enough, so transistors went 3D."
  - Bad: "Why did transistors go 3D?" with the same back (pick one format)

- **Front (`q`):** the hook for that format. Never use the word **answer** on the front.
- **Back (`a`): short.** At most two tight sentences or three bullets, about **45 words**.
  Give the mechanism and the number that carries it, nothing more. Good back: "EUV prints with
  **13.5 nm** light, far shorter than earlier tools, so one exposure draws finer features without
  extra passes."
- **Cue (`cue`)**: leave it out. The front already says what to recall.
- **Quote (`quote`, optional)**: one line from the transcript **word for word** — captions must match verbatim even if
  the wording is messy. Pick a **clean passage** that still proves the back; fix garbled words only in the **answer**, not in
  `quote`. save_deck hides quotes that are not really there.
- **Image (`image`, optional)**: when a **diagram or structure** already exists (cross-section, plot,
  architecture sketch) on Wikipedia or similar with a clear licence. Search Wikimedia Commons first;
  include `url`, `alt`, `credit`, `license`, and `source_page`. **Never** use logos, brand marks,
  product shots, or portraits — they do not teach the card. The picture must show a **mechanism,
  structure, or data**. Do not copy copyrighted paper figures; link the paper in `further_reading`.
- **Figure (`figure`, optional)**: step-by-step mechanisms nothing else has drawn: message flows,
  splits, comparisons your back walks through. **Prefer `figure`** for payment paths and flows.
  Use `image` only when a real explanatory diagram exists (not a trademark).
  - `{{"type": "sequence", "caption", "actors": [2-5], "messages": [["from", "to", "label"], ...]}}` who talks to whom
  - `{{"type": "flow", "caption", "steps": ["...", ...]}}` a chain of steps
  - `{{"type": "split", "caption", "unit": "%", "parts": [["label", number], ...]}}` how a total divides
  - `{{"type": "compare", "caption", "columns": [{{"title", "items": [...]}}, {{"title", "items": [...]}}]}}`
  - `{{"type": "hub", "caption", "n": 6, "hub": "name"}}` everyone-to-everyone against one hub
- **`kind`**: the first that fits. `surprise` (breaks what you'd expect), `aha` (a reason that
  makes it click), `model` (a mechanism or path you could draw), `unique` (an example or
  experiment found only here), `number` (a number the argument rests on), `term` (jargon the
  rest needs; ask what it does), `debate` (an argument with two sides; give both). Most cards
  should be `aha`, `model` or `surprise`.

## The five checks (Andy Matuschak)

1. **Focused.** One idea per card.
2. **Precise.** The prompt points at one thing.
3. **Consistent.** The same answer every time it is reviewed.
4. **Tractable.** Recallable about 90% of the time; if not, split it.
5. **Effortful.** The front must not contain the answer.

## Style and faithfulness

- Fronts stand alone: never "this" or "the approach" for something on another card.
- Plain words. Define jargon the first time. Markdown; math in `$...$` or `$$...$$`.
- Don't invent facts or numbers. Clarify garbled captions in the **answer** only; keep the **quote** verbatim.

## The summary (goes first)

The deck opens with **the talk in brief**, written from the transcript, before any card:

- `overview`: 3–5 sentences: what the talk is about, its main argument, and where it ends up.
- `parts`: one per stretch of the talk (**3–8 parts**, in time order, matching your topics where it fits):
  a plain title, `t_s` where that stretch starts, and **2–5 sentences** on what is said there: the claims,
  the reasons and the key numbers. Use **bold** for the few terms a reader should remember.
- Only what the speaker says. No opinions, no "the speaker then talks about…", no sponsor reads or small talk.
- The summary orients; the cards make you recall. Don't copy card answers into it word for word.

## Deck shape

- Merge the transcript into **4–9 idea topics** named by the idea (not YouTube chapters). Never use
  "Part N (0:00–10:00)", "<Untitled Chapter 1>", sponsor chapters, or joke/raw chapter titles.
  Set `start_s` where each topic starts; keep time order.
- **Deck size:** about **8–12 cards per 30 minutes** of idea-dense talk, **hard cap 40**. Advice or motivational
  talks may finish at **5–15** cards; a short deck is fine. Within a topic, keep only **2–5 strong cards**; never pad.
- Within a topic, order cards so each builds on the last.
- Set `t_s` only where the `[mm:ss]` markers show it.
- Optional **`notes`** per section: 1–4 short markdown bullets (≤ 40 words each) that frame the topic; not card text.
- `title`: "<Short subject>: <what it explains>". Don't use the video's clickbait or people's names.
- List what you left out in a top-level `"skipped": [{{"title", "start_s", "reason"}}]`.
- Optional `further_reading`: `[{{"title", "url"}}]` for papers or articles worth opening after the deck.

## Before you save

1. **Skipped audit:** For every item in `"skipped"`, write the `reason` as exactly one line:
   `no mechanism/cause/trade-off` — unless you truly dropped it for that. If the segment explains
   *why* something failed, *what* was traded off, or *how* a process works, **make a card** instead.
2. Read the fronts alone. Would a stranger want each answer? Cut the weakest fifth, then call
   `save_deck`, and fix every warning it returns (including when `skipped` looks like a lesson).
"""

PROFILE_BLOCK = """\
## Who these cards are for

- Level: **{level}**
- Background: {background}
- Interests: {interests}
- Language: write the cards in **{language}**
- Analogies: {analogies}
- Numbers: {numbers}
- Math: {math}
- Avoid: {avoid}

Pitch the cards at this person: don't define what they already know; do define
jargon beyond their background the first time it appears (a card of its own if
it's central).
"""

SCHEMA_BLOCK = """\
## Output format (deck.json, schema 1)

Call `save_deck` with one JSON object:

```json
{{
  "schema": 1,
  "slug": "<the slug from fetch_video>",
  "title": "<Short subject>: <what it explains>",
  "video": <the video object from fetch_video, unchanged>,
  "profile_used": "{profile_name}",
  "fit": <the fit object from fetch_video, plus "override": true only if the user insisted>,
  "sections": [
    {{"title": "<topic title>", "start_s": <where the topic starts, seconds>,
      "notes": ["<optional section note>"],
      "cards": [
        {{"id": "<short-unique-id, e.g. flow-1>", "format": "question|fact|lesson",
          "q": "<front for that format>", "a": "<explanation>",
          "kind": "{kinds}", "t_s": <optional seconds>, "quote": "<optional verbatim line>",
          "image": {{"url", "alt", "credit", "license", "source_page"}},
          "figure": <optional step diagram>,
          "tags": ["optional", "tags"]}}
      ]}}
  ],
  "summary": {{"overview": "<3-5 sentences>",
              "parts": [{{"title": "<part title>", "t_s": <seconds>, "text": "<2-5 sentences>"}}]}},
  "further_reading": [{{"title": "<paper or article>", "url": "<https://...>"}}]
}}
```

`kind` is one of: {kinds_list}. Card ids must be unique in the deck.
If `save_deck` returns errors, fix exactly those and call it again.
"""


def _yes_no(flag: bool, yes: str, no: str) -> str:
    return yes if flag else no


_MATH = {
    "none": "avoid math notation; explain in words",
    "when essential": "use LaTeX only when the formula is the point",
    "full": "use LaTeX freely; formula cards are welcome",
}


def render_guidelines(profile: dict | None = None) -> str:
    """The full instruction block: rules + the active profile + output schema."""
    p = profile if profile is not None else load_profile()
    style = p.get("style") or {}
    rules = GUIDELINES
    prof = PROFILE_BLOCK.format(
        level=p.get("level", "beginner-intermediate"),
        background=p.get("background") or "not specified",
        interests=", ".join(p.get("interests") or []) or "none set — write for a general reader",
        language=p.get("language", "en"),
        analogies=_yes_no(style.get("analogies", True),
                          "welcome, when an analogy makes an idea click (put it in the answer)",
                          "don't use analogies; stay literal"),
        numbers=_yes_no(style.get("include_numbers", True),
                        "include the key numbers the speaker gives",
                        "skip number cards unless a number is central to the argument"),
        math=_MATH.get(style.get("math", "when essential"), style.get("math", "when essential")),
        avoid=", ".join(p.get("avoid") or []) or "nothing in particular",
    )
    schema = SCHEMA_BLOCK.format(profile_name=p.get("name", "default"),
                                 kinds="|".join(KINDS),
                                 kinds_list=", ".join(f"`{k}`" for k in KINDS))
    return f"{rules}\n{prof}\n{schema}"
