# AI usage

We used AI tools as helpers. Every member can explain the code in their part. AI output was never merged without running it and reading it.

## Tools

| AI tool | Who used it | Used for | What we checked or changed |
|---|---|---|---|
| Claude (Anthropic) | Aitore (24B031796) | Development plan for the application part, split into phases; suggestions for Angular frontend code (catalogue, booking flow, filters, favorites, guide cabinet, dashboard) | Ran each piece locally, fixed compile errors, connected it to our real API endpoints and translation keys, and checked the screens in the browser before committing |

## What AI did NOT do

- AI did not decide the database design, business rules (seat limits, review eligibility, booking expiry) or the roles. These come from our requirements.
- No real passwords, keys or personal data were given to AI tools.

## How we checked AI output

- **Tests:** full Django suite, `python manage.py test` (152 tests; 1 known failure in the review queue, listed in README).
- **Database:** `db/verify_constraints.sql` on PostgreSQL (22 PASS, 0 FAIL).
- **Translations:** EN/RU/KK key check (423 keys, no missing keys) and an Angular development build.
- **Manual:** browser check of catalogue, search, language switch and admin dashboard (screenshots in the group report).

