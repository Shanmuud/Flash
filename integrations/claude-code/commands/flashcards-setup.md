---
description: Interview the user and save their flashcard profile
disable-model-invocation: true
---

Run the podcast-flashcards setup flow.

1. Call `get_profile` and show the current profile.
2. Interview the user for only what they want to change:
   - level (beginner / beginner-intermediate / advanced)
   - background
   - interests
   - cards per section (a low and high bound)
   - analogies yes/no
   - math depth (`avoid` / `when essential` / `include formulas`)
   - language
3. Call `update_profile` with **only the changed fields**. Nested style keys go under `style` (use `style.math`, not a top-level `math` key).
4. Call `get_profile` again and confirm what was saved.

Example profiles live in `integrations/profiles/` (`beginner-student`, `ml-engineer`, `casual-listener`) if the user wants a starting point.
