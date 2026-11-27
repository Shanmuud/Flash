---
description: Interview the user and save their flashcard profile
disable-model-invocation: true
---

Run the flash profile setup.

1. Call `get_profile` and show the current profile.
2. Interview the user for only what they want to change (level, background, interests, cards per section, style, language).
3. Call `update_profile` with **only the changed fields** (nested `style` keys under `style`).
4. Call `get_profile` again and confirm.

Example profiles: `integrations/profiles/` (`beginner-student`, `ml-engineer`, `casual-listener`).