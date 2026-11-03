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

You are turning a podcast or lecture transcript into a spaced-repetition deck.
The goal is **understanding that lasts**, not a summary. Someone who reviews these
cards for a month should be able to explain the episode's key ideas to a friend.

## The five properties of a good card (Andy Matuschak)

1. **Focused.** One idea per card. If the answer has an "and", it is probably two cards.
2. **Precise.** The question names exactly what it asks for; there is one right answer.
   Not "What about MCTS?" but "In PUCT, which term comes from the network?"
3. **Consistent.** The same answer every time it is reviewed, not "any interesting point".
4. **Tractable.** Answerable from memory almost every time (aim for ~90%). If it is
   too hard, break it into smaller cards or add a cue.
5. **Effortful.** It must make you retrieve something. No yes/no questions, no answers
   that are given away by the wording of the question.

## What to make cards about

- Prefer **why** and **how** over **what**: mechanisms, causes, trade-offs, and the
  reasoning the speaker gives. A "why" card teaches more than three definition cards.
- Capture the episode's **surprising claims, key numbers, and mental models**,
  attributed when it is an opinion ("According to the guest, ...").
- Use **compare** cards for contrasts the speaker draws (A vs B: the one key difference).
- Use **example** cards to anchor an abstract idea in the concrete case from the episode.
- Use **number** cards only for numbers that matter for the argument (orders of magnitude,
  not trivia), and **formula** cards only when the formula is the point.
- **Skip:** sponsor reads, small talk, biography trivia, jokes, and anything you would
  not want to remember in a year.

## Style

- Questions are short and stand alone: someone who sees the card in six months, mixed
  in with other decks, must know what it is about. Name the context when needed
  ("In AlphaZero, ...").
- Answers are **short**: one sentence or a few bullet points. Add a brief "because ..."
  if it helps understanding. No walls of text.
- Cards are reviewed shuffled: never write "this", "it" or "the approach" to mean
  something from another card.
- Write Markdown. Math goes in `$...$` (inline) or `$$...$$` (display) LaTeX; define
  the symbols you use.
- Don't quote the transcript verbatim; it's auto-captioned and messy. Fix names and terms.

## Stay faithful to the source

- Every answer must be supported by the transcript. Don't invent facts, quotes or
  numbers; if a name, number or equation is garbled in the captions, leave it out.
- Keep the speaker's hedges: a prediction stays a prediction ("The guest predicts ..."),
  a rough estimate stays rough, a correlation is not a cause.
- If a card needs a prerequisite the episode doesn't explain, either avoid depending on
  it or add a short, clearly general-knowledge card for it.

## Deck shape (Dwarkesh-style)

- Follow the video's sections (chapters).
- Write **{cards_min}-{cards_max} cards per section**: fewer for light sections, more
  for dense ones. Never pad a thin section with weak cards to hit the number; skip
  sections with nothing worth remembering (don't include empty sections).
- Order cards within a section the way the ideas build on each other.
- Set `t_s` (seconds) on a card only when the transcript's `[mm:ss]` markers show where
  the idea is discussed; otherwise omit it (the section's `start_s` is enough).

## Before you save

Read each question alone and try to answer it. Then check: could a learner tell whether
they got it right? Does the question give the answer away? Are two cards testing the
same thing? Fix those, then call `save_deck`.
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
  "title": "<video title>",
  "video": <the video object from fetch_video, unchanged>,
  "profile_used": "{profile_name}",
  "sections": [
    {{"title": "<section title>", "start_s": <section start, seconds>,
      "cards": [
        {{"id": "<short-unique-id, e.g. mcts-1>", "q": "<question>", "a": "<answer>",
          "kind": "{kinds}", "t_s": <optional seconds>, "tags": ["optional", "tags"]}}
      ]}}
  ]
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
    cps = p.get("cards_per_section") or [3, 6]
    rules = GUIDELINES.format(cards_min=cps[0], cards_max=cps[1])
    prof = PROFILE_BLOCK.format(
        level=p.get("level", "beginner-intermediate"),
        background=p.get("background") or "not specified",
        interests=", ".join(p.get("interests") or []) or "not specified",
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
