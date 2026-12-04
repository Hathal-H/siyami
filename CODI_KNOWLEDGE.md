# CODI_KNOWLEDGE — صيامي

- **App:** صيامي (Siyami), intermittent-fasting tracker, inspired by FitFast
- **Stack:** single-file HTML/CSS/JS, no build, no backend; Arabic RTL; fonts Tajawal + IBM Plex Sans Arabic
- **Version studied:** v0.1.0 — 2026-12-04

## Structure
- `index.html` — whole app (3 views: timer, log, weight)
- `tests/test_app.py` — Playwright + pytest regression set
- `README.md`

## Data model (localStorage key `siyami-v1`)
- `plan`: '13' | '16' | '18' | '20' | '23' (fasting hours)
- `start`: ms timestamp of running fast or null
- `hist[]`: `{s, e, g, h}` start, end, goal hours, actual hours
- `weights[]`: `{t, v}` newest first

## Business rules
- Fast is complete when actual hours ≥ goal hours — in code
- Streak = consecutive days (ending today or yesterday) with ≥1 completed fast — in code
- Weight accepted only 20–300 kg — in code
- Changing plan during a fast recalculates the goal — in code

## Known gaps
- Notifications not implemented (need a hosted page / PWA service worker)
- Data is per-browser only; no sync or accounts
- No recipes / AI coach yet

## Tests (last run 2026-12-04): 9/9 passed
