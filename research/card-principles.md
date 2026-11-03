# Card-writing principles for podcast-flashcards

Reviewed 2026-11-04. Builder handoff for `guidelines.py`; this document does not change CONTRACT.md. The host agent writes cards. The server supplies instructions, validates, and exports them.

## What the sources support

Andy Matuschak proposes five qualities for retrieval prompts: focused, precise, consistent, tractable, and effortful. In practice, target one recall operation, specify the requested answer, make success recognizable, provide enough context, and avoid giving away the answer. He presents these as craft guidance informed by research and experience, not universal experimental laws. [How to write good prompts](https://andymatuschak.org/prompts/)

In *Why books don't work*, Matuschak challenges the assumption that receiving an explanation creates understanding. Feeling familiar with an argument can conceal gaps that only appear when trying to use or explain it. Product implication: preserve access to the explanation, but ask the learner to do something with the idea before revealing an answer. The essay is a design argument, not a controlled evaluation of this app. [Why books don't work](https://andymatuschak.org/books/)

Michael Nielsen describes breaking troublesome questions into smaller units, connecting facts, and learning through the work of authoring cards. Atomicity depends on prior knowledge: an expert's single idea may be several prerequisites for a beginner. Product implication: generated decks should be editable, with a way to split confusing cards and add personal connections. Automated authorship does not reproduce all the cognitive work of writing one's own cards. [Augmenting Long-term Memory](https://augmentingcognition.com/ltm.html)

The inspected Dwarkesh Eric Jang deck groups numbered questions into timestamped topic sections, offers answer expansion, and provides Anki, Markdown, and transcript downloads. It includes mechanisms and equations as well as facts. Borrow this navigable structure; do not treat every existing question or simplification as a scientific gold standard. The contract's 3–6 cards per section is a product default, not a measured optimum. [Live reference deck](https://flashcards.dwarkesh.com/eric-jang/)

## Checklist for the host agent

The following is the project's operational policy, combining the sources above with schema and provenance requirements.

1. Read the active profile and each transcript section before drafting. Choose durable ideas relevant to the learner's goals; skip sponsors and guest trivia unless explicitly requested.
2. Write down the intended learning target before the question. If two targets can be passed or failed independently, split them.
3. Name the subject in the question. Avoid “this,” “it,” “the approach,” or references to an earlier card that disappear in shuffled review.
4. Ask for a bounded answer: a cause, a distinguishing feature, a next step, a defined quantity, or a specific worked case. Prefer why/how when the source supplies an explanation.
5. Keep the answer short enough to grade after recall. One or two sentences is a useful default, not a hard character limit. Include necessary conditions and units.
6. Preserve uncertainty and attribution. “The speaker predicts…” must remain a prediction. Do not turn correlations into causes or rough estimates into exact constants.
7. Check the source span for every factual answer. Resolve transcription ambiguities before using a number, name, or equation; omit unsupported cards instead of repairing the source from imagination.
8. Match prerequisites to the profile. If a term is unexplained in the transcript, either add a clearly labeled, separately sourced prerequisite or avoid depending on it. Do not invent a speaker quotation.
9. Keep essential mathematical notation and define symbols. Ask about the formula's use or one component as well as recall when appropriate; do not add algebra merely to look technical.
10. Draft 3–6 cards per substantive section by default. Return fewer when the source is thin; report that choice instead of filling a quota with weak cards. Use the profile's requested range when different.
11. Assign one allowed `kind`, stable unique `id`, and concise topic tags. Use `t_s` only when supported by transcript timing. Otherwise omit it; section `start_s` remains required.
12. Review the deck for repeated learning targets, contradictory claims, answer leakage, and questions that can be answered by grammar alone. Correct before `save_deck`.

A useful final check is to read only the question and attempt an answer. Then reveal the answer and ask whether a learner could judge success without guessing the author's intention. This is an editorial test, not proof of learning effectiveness.

## Original before/after rewrites

These synthetic examples illustrate edits; none are quotations from a podcast.

| Failure | Before | After: question → answer |
| --- | --- | --- |
| Multiple targets | “What is a cache, how does it work, and why is it useful?” | “What makes a request a cache hit?” → “The requested result is available in the cache.” |
| Missing referent | “Why is this faster?” | “Why can a cache hit reduce request latency?” → “It can avoid retrieving or recomputing the result.” |
| Unbounded scope | “Explain probability.” | “What does $P(A\mid B)$ condition on?” → “The event $B$ having occurred.” |
| Leading yes/no | “Does a cache store results so they can be reused?” | “What does a cache retain for a later request?” → “A previously computed or retrieved result.” |
| Lost qualification | “Caching always helps.” | “When can caching provide little reuse benefit?” → “When subsequent requests rarely need the stored results.” |
| Irrelevant precision | “The example took 8.00341 ms; memorize it.” | “In the stated example, is latency on the order of milliseconds or seconds?” → “Milliseconds.” Use only if the scale matters. |
| Answer too long | “List every failure mode and solution.” | “What makes a cached result stale?” → “Its source has changed since the cached copy was produced.” |
| Made-up timestamp | “Set every card's `t_s` to the chapter start.” | Omit unknown `t_s`; retain the real chapter start on the section. |

## Twenty reference-quality example cards

These are original editorial fixtures for a fictional introductory lesson on a simple cache. They demonstrate all seven schema-v1 kinds. They are not extracted from any cited author, Dwarkesh episode, or the canonical fixture video. Do not ship them as a real-video deck. A live card must be supported by its own transcript.

Lesson assumptions: a request is a hit if its result is in the cache and otherwise a miss; a hit costs 2 ms total and a miss 12 ms total, including the lookup. For the numeric example, 80 of 100 requests hit. An entry created at second 20 has a ten-second lifetime and is considered expired when current time is at least its expiry time. A capacity-two least-recently-used cache evicts the entry used least recently. These stipulated rules make the examples independently checkable.

The JSON is an array of card objects for insertion into `sections[].cards`, not a complete deck. Suggested groups of five: meaning, arithmetic, freshness, and eviction. No timestamps are supplied because there is no real recording.

```json
[
  {"id":"cache-01","q":"What makes a request a cache hit?","a":"The requested result is available in the cache.","kind":"concept","tags":["cache","hit"]},
  {"id":"cache-02","q":"What makes a request a cache miss?","a":"The requested result is absent from the cache.","kind":"concept","tags":["cache","miss"]},
  {"id":"cache-03","q":"Why can reusing a cached result reduce latency?","a":"It can avoid the work of retrieving or recomputing that result.","kind":"why","tags":["cache","latency"]},
  {"id":"cache-04","q":"In a cache, what distinguishes a hit from a miss?","a":"A hit finds the requested result in the cache; a miss does not.","kind":"compare","tags":["cache","hit","miss"]},
  {"id":"cache-05","q":"A cache contains the result for key A. A request for A finds it there. What event occurred?","a":"A cache hit.","kind":"example","tags":["cache","hit"]},
  {"id":"cache-06","q":"How do you calculate the observed hit rate from a request log?","a":"Divide the number of hits by the total number of requests.","kind":"how","tags":["cache","hit-rate"]},
  {"id":"cache-07","q":"A request log contains 80 hits in 100 requests. What is its hit rate?","a":"80%.","kind":"number","tags":["cache","hit-rate"]},
  {"id":"cache-08","q":"If every request is either a hit or a miss, express miss rate in terms of hit rate h.","a":"$1-h$.","kind":"formula","tags":["cache","miss-rate"]},
  {"id":"cache-09","q":"With hit probability h and total hit/miss latencies L_h and L_m, what is mean request latency?","a":"$hL_h+(1-h)L_m$.","kind":"formula","tags":["cache","mean-latency"]},
  {"id":"cache-10","q":"Hits take 2 ms total, misses 12 ms total, and 80% of requests hit. What is mean latency?","a":"$0.8(2)+0.2(12)=4$ ms.","kind":"number","tags":["cache","mean-latency"]},
  {"id":"cache-11","q":"What makes a cached result stale?","a":"The source has changed since that cached copy was produced.","kind":"concept","tags":["cache","freshness"]},
  {"id":"cache-12","q":"Why does finding a cached result not prove it matches the source now?","a":"The source may have changed while the cache retained an older copy.","kind":"why","tags":["cache","freshness"]},
  {"id":"cache-13","q":"How can a cache stop serving a copy it has identified as stale?","a":"Invalidate or replace that cached copy.","kind":"how","tags":["cache","invalidation"]},
  {"id":"cache-14","q":"In a fixed-lifetime cache, how is expiry time computed from creation time t and lifetime d?","a":"$t+d$.","kind":"formula","tags":["cache","expiry"]},
  {"id":"cache-15","q":"An entry is created at second 20 with a ten-second lifetime. At what time does it expire?","a":"At second 30.","kind":"number","tags":["cache","expiry"]},
  {"id":"cache-16","q":"What distinguishes expiration from eviction to make space?","a":"Expiration ends an entry's allowed lifetime; space eviction removes an entry because capacity is needed.","kind":"compare","tags":["cache","expiry","eviction"]},
  {"id":"cache-17","q":"Which entry does a least-recently-used cache evict when it needs space?","a":"The entry whose most recent use is oldest.","kind":"concept","tags":["cache","lru"]},
  {"id":"cache-18","q":"A full two-entry LRU cache holds A and B. A was used most recently. Which entry is evicted to insert C?","a":"B.","kind":"example","tags":["cache","lru"]},
  {"id":"cache-19","q":"Why can a workload that never requests the same result twice gain little from result reuse in a cache?","a":"Stored results are not requested again, so there are no reuse hits.","kind":"why","tags":["cache","reuse"]},
  {"id":"cache-20","q":"How should a fixed-lifetime cache test expiry if an entry is expired at or after its expiry time?","a":"Compare current time with expiry time; expire the entry when current time is greater than or equal to it.","kind":"how","tags":["cache","expiry"]}
]
```

These examples deliberately include overlapping targets to show alternative card forms. A production generator should choose among near-duplicates such as 01/04/05 based on the learner's needs, rather than automatically retaining the whole example set. “Gold-standard” here means an editorial reference, not a dataset validated by a learning experiment.

## Builder acceptance checks

- All 20 IDs are unique and all seven allowed kinds appear. `q` and `a` are nonempty strings; tags are lists of strings. JSON escapes must survive parsing.
- A saved production deck still needs the schema-v1 outer envelope, source video metadata, section titles, and `start_s`; this array alone is not a valid deck.
- Numerical assertions in the synthetic lesson are 0.8 hit rate, 0.2 miss rate, 4 ms mean latency, and expiry at 30 seconds.
- Source fidelity is a host-agent responsibility. Schema validation cannot prove the truth of an answer or the accuracy of a timestamp.
- Keep the canonical fixture unchanged. Its simplified Move-78 explanation should not be promoted into a claim that tiny priors make a move impossible to explore or completely explain every historical error.
