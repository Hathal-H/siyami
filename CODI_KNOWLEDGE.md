# CODI_KNOWLEDGE — صيامي

- **App:** صيامي (Siyami), intermittent-fasting tracker, inspired by FitFast
- **Stack:** single-file HTML/CSS/JS, no build, no backend; Arabic RTL; fonts Tajawal + IBM Plex Sans Arabic
- **Version studied:** v0.16.0 — 2026-12-27

## Structure
- `index.html` — whole app (4 views: timer, log, recipes, weight)
- `tests/test_app.py` — Playwright + pytest regression set
- `brand/` logos, tokens.json, brand book
- `icons/`, `manifest.webmanifest` install icons
- `README.md`

## Data model (localStorage key `siyami-v1`)
- `plan`: '13' | '16' | '18' | '20' | '23' (fasting hours)
- `start`: ms timestamp of running fast or null
- `hist[]`: `{s, e, g, h}` start, end, goal hours, actual hours
- `weights[]`: `{t, v}` newest first
- `notif {end,pre}`, `fired {pre,end}` (key = start-plan), `daily` 'HH:MM' (v0.4.0)
- `waterGoal` (4–16), `waterLog {YYYY-MM-DD: n}` (v0.5.0)
- `hunger {type, scores{brain,gut,emo,slow}, at}` or null (v0.6.0)
- `alarm {on, mode, snooze}` (v0.7.0)
- `updatedAt`, `deleted {h:[start ms], w:[t ms]}` (v0.8.0, sync bookkeeping)
- `favs[]`: favourite recipe ids (added v0.2.0; old saves without it still load)
- Recipes are a static array `R` in index.html (20 items, cats: iftar 7 / main 9 / snack 4); nutrition is approximate per serving

## Business rules
- Fast is complete when actual hours ≥ goal hours — in code
- Streak = consecutive days (ending today or yesterday) with ≥1 completed fast — in code
- Weight accepted only 20–300 kg — in code
- Changing plan during a fast recalculates the goal — in code

## Support target
- Must run on Safari 16 (iPhone 8/8 Plus/X). No light-dark(), color-mix(), :has(), container queries, ??=, .at(), etc. — `test_no_features_old_iphones_cannot_run` enforces it.
- No real Safari 16 in the test sandbox (Playwright WebKit not installed); final check is on the user's phone.

## Known gaps
- Notifications only fire while the app is open/in background (no push server); calendar .ics is the reliable path. Real delivery not testable in headless Chromium — verify on phone
- Data is per-browser only; no sync or accounts
- No AI coach yet; recipes are static (no images, no portion scaling)

## Changes
- v0.8.0: account + sync. Firebase project `siyami-b88ab` (Spark/free, no Analytics/Gemini), Email/Password auth only (Google sign-in in an iOS home-screen app on GitHub Pages is unreliable: authDomain ≠ app domain), authorized domain hathal-h.github.io, Firestore (default) in me-central1 (Doha). Doc users/{uid} = {v:1, updatedAt:int, state:map}; rules: owner-only, keys hasOnly [state,updatedAt,v] (rules live in the console, copy in firestore.rules). SDK 10.14.1 compat from gstatic, loaded only when the user touches the account form or was signed in before (siyami-acct in localStorage). save() stamps S.updatedAt and queues a debounced push; saveLocal() for device-only writes (fired, snooze) so they never look newer. Merge: scalars from the newer doc; hist/weights union by s/t minus tombstones (S.deleted {h,w}, last 500); waterLog newer wins per day. Live updates via onSnapshot (ignores pending writes). Tests use window.__siyamiCloud fake (same interface) — real Firebase not reachable from the test sandbox.
- v0.7.0: fasting-start alarm. S.alarm {on, mode fixed|auto, snooze}; fixed uses S.daily HH:MM, auto = last fast end + (24 − plan hours). Rings once per key (S.fired.alarm), only within 2h after due, never while fasting; enabling/changing late marks it fired so it doesn't ring at once. Sound = WebAudio chime (unlocked on first tap, needed on iOS) + vibrate + notify(); ring card with start/snooze/dismiss. Calendar .ics now has ACTION:AUDIO. Only rings while app open/in background — calendar for closed app.
- 2026-12-05: CONFIRMED by user — app works on iPhone 8 Plus (v0.6.0). So the v0.5.3 change fixed it: strict-mode IIFE instead of a sloppy-mode block with function declarations (JSC vs V8 difference), plus per-part start-up. Keep the script strict and keep the Safari-16 feature ban test.
- v0.6.0: hunger-type quiz on timer tab (6 Qs → brain/gut/emo/slow, own wording based on Mayo Clinic obesity phenotypes; NOT Dr. Saif Al-Jarrah's paid «نظام الفطرة» content or animal names). Result in S.hunger {type,scores,at}, suggests a plan (gut→13, others→16), kept in backup (validated in cleanImport).
- v0.5.3: iPhone 8 Plus still dead after v0.5.2 (CSS fixed, but no JS-rendered content and no taps → main script stops at start-up). Cause not found statically (no Safari 15/16-unsupported syntax). Changes: script is now a strict-mode IIFE (was a sloppy-mode block with function declarations, where JSC and V8 differ), start-up renders wrapped one by one (safe()), on-screen ES5 error reporter (#errbox) shows message + line + userAgent. Waiting for the user's screenshot of #errbox.
- v0.5.2: FIX iPhone 8 Plus (iOS 16 / Safari 16): CSS light-dark() unsupported → all theme colours invalid → transparent cards/buttons/tab bar, ring gone. Replaced with plain vars + prefers-color-scheme media + [data-theme]. Added test that bans features Safari 16 lacks. Tests now served over http (file:// lost localStorage writes on reload at random) with web fonts blocked (late fonts shifted buttons).
- v0.5.1: theme switch in header (S.theme auto|light|dark → html[data-theme]; inline head script applies it before paint; CSS already used light-dark())
- v0.5.0: backup export/import (JSON {app:'siyami',format:1,data}, import sanitized by cleanImport, confirm dialog), water counter (waterLog by local date, 60 days kept, goal 4–16), weekly report (7 days by fast end date vs previous 7), fasting stages (general info, labelled not medical), recipes 12→20. Lesson: async file reads in tests need expect() waits.
- v0.4.0: reminders (Notification via sw.js, fired once per fast via S.fired; .ics export for iftar + daily start), iftar suggestions (shown when goal reached or ≤3h after a fast ended), edit start time (no future, ≤48h back). Fixed: [hidden] was overridden by display rules.
- v0.3.0: brand identity added (brand/ logos+tokens+brand book, icons/ PNG 180/192/512 + SVG, manifest.webmanifest, mark in header). Design system artifact: https://claude.ai/artifact/M2rUD2qWBUea3jUTLHNdV9
- v0.2.3: back to the 'الغروب' palette (user's final choice: orange #FF7A3D fasting, teal #0FA3A3 eating/success)
- v0.2.2: palette changed to 'نعناع ولبن' (mint #17805F/#2BB58A family fasting, coral #FF8C69 eating/success, #EEF7F3 cards); darker mint used for white-text contrast
- v0.2.1: palette changed to 'ليل وتمر' (indigo #3B4A7A fasting, date #C98B4B eating/success, sand #F4EEE6 cards), light+dark
- v0.2.0: Recipes tab (search, category filter, favourites, detail view)

## Tests (last run 2026-12-27): 146/146 passed

- v0.9.0: weekly challenge (derived from hist/waterLog/weights, no new state, so nothing to sync; week starts Saturday; 5 challenges rotate by week index = weeks since epoch % 5), month calendar view (mOff offset, max 24 months back), share card drawn on a 1080x1350 canvas (navigator.share with file when canShare, else PNG download). Tests (70 total) fix time with page.clock.set_fixed_time and mirror the week-index formula in Python.
- v0.10.0: palettes. Tokens per palette (sun, onsun, sunD, eat, bg, ink, mute, card, line, sel, hero, onhero, hchip, shadow) in 4 palettes x light/dark, selected by html[data-pal] (sunset = no attribute). S.palette synced like other scalars; new user default 'dijla', stored state without palette = 'sunset' (early inline script + load code + cleanImport agree). Header mark glyph, theme-color meta and share-card gradient follow the palette. Contrast of every pair was checked (>=4.5 text, >=3 ring; sunset ring 2.5 kept as the original identity) and is tested for all 8 combos. Home-screen icon is fixed (iOS can't switch it): Dijla clock+wave, PNGs full-bleed. Text colours on --sun backgrounds must use var(--onsun), never a hard-coded ink.
- v0.11.0: APP_VER const in index.html + version.json (a test keeps them equal; BUMP BOTH on every release). App fetches version.json (no-store, cache-busted) at start, 1.5s after load, and on return to foreground (>10 min); newer remote -> sticky banner + 'حدّث الآن' (clears Cache Storage, reloads with ?u=timestamp so iOS home-screen app fetches fresh HTML). Failures are silent unless the user taps 'تحقق من التحديث'.
- v0.12.0: finishFast(end) shared by 'أنهِ الصيام' (now) and #endForm (chosen end: after start+1min, not future, max 72h). History row ✎ opens #eDlg to edit start/end of a finished fast. Sync rule: changing a fast's START changes its id, so the old s is tombstoned (tomb) and the new one un-tombstoned; unchanged fields keep their exact ms (datetime-local only has minute precision, so compare via localInput before overwriting). Same-s entries merge with the newer updatedAt winning. List is re-sorted by s desc after edits.
- v0.13.0: PLANS now 13,14,16,18,20,21,23. `#win` line under the ring (fast window / eating window from S.start+plan, or plan hours when idle). Week strip (`#wkStrip`, `#wkInfo`, renderStrip/showDay, Saturday start, derived from hist). Quiz: `S.quiz` = null | {skip:true} | {at,flag:true} (health/age warning, NO plan suggested) | {plan,at,flag:false}; QS (7 questions) + quizPlan() (experience caps the level: none<=14, some<=16, regular<=20; age 60+ capped at 14; u18/pregnant/chronic-or-meds/eating-disorder history => warning only); quiz dialog `#qDlg` lives OUTSIDE the views (dialogs inside #v-log are invisible on other tabs); cleanImport validates S.quiz. Long challenges (`#lchal`: 7-day streak, 20 of last 30 days) and 12 badges (`#badges`) are all derived from hist/weights, so no new sync state. Recipes 20->60 (+ pseudo categories: low <=300 kcal, prot >=20 g, plan = 7-day meal plan MEALP n/l, guide = GUIDE sections). Do NOT reuse class .chnum for new UI (tests locate it unscoped).
- v0.14.0: stage markers on the ring (renderMarks, #marks buttons absolutely placed at angle h/plan hours, only stages with h < plan hours; #stgTip explanation). `.ring>svg` must stay a child selector, otherwise the marker icons get rotated -90deg.
- v0.15.0: a fast counts for dayOf(x) = x.d || end date; ALWAYS use dayOf/dayTs for day/week/month grouping (history title used start date before, which looked like fasts jumping a day). x.d is set only when the user picks a day other than the end date (must be within start..end). #addFast adds a missed fast (editIdx=-1, overlap rejected). Water is ml in S.wml (+S.wgoal, S.cup, S.bot); old S.waterLog cups = 250 ml fallback via mlOf().
- v0.16.0: rules follow the user's skill fitness-nutrition-coach. calcNeeds(S.body): Mifflin-St Jeor, loss -15% (floor max(BMR,1500 m/1200 f)), gain +8%, protein 1.6 g/kg (BMI>=30 uses weight at BMI 25), fat 28%, fibre 14 g/1000 kcal. No numbers for under 18, health conditions or flagged quiz (also removes saved S.body and hides meal plan). Meal plan adds SIDES to reach the target. Weekly weight average (#wavg) warns above 1% loss/week. Keep these limits in any future nutrition feature.
- v0.17.0: welcome journey replaces the v0.13 quiz (ST list + quizPlan in index.html; S.journey={at,weeks[4]}, S.tw). Auto-opens once for an empty app (localStorage `siyami-ob`). Health/age gate first; BMI<18.5 gets no plan.
  Bug fixed: a re-added missed fast vanished. Entry id is its start time `s`, suggested times repeat, so an old tombstone on another device matched it (merge unions tombstones). Adds/changed starts are now shifted by <1s. Also a `storage` listener stops a second open copy overwriting localStorage. Both reproduced in tests before the fix.
- v0.16.1: Android installed app painted the system navigation bar with the manifest theme_color (blue). manifest theme_color and the initial meta theme-color are now #FBF5E8; applyPalette still sets the meta to the header colour for the status bar. Installed WebAPKs pick up manifest changes late; reinstall to see it at once. Not verified on a real Samsung.

- v0.18.1 = v0.17.0 UI (tiles/panes reverted at user request; kept in commit 4c6be6f). Number goes up because the update banner only fires for a higher version.

- v0.19.0: S.quiz.a keeps the answers (flagged results store only the flag); summary re-rendered from them (qView). cleanAnswers validates imports. mergeState: quiz/journey/tw follow quiz.at; an empty device signing in for the first time (localStorage siyami-synced) adopts the account scalars. 150 tests.

- v0.20.0 sync: S.ft per-item timestamps (stamped in save() by diffing units()); mergeState is per item (legacy docs fall back to updatedAt); pushNow = get, merge, put; resume() on focus/visibility/pageshow re-reads and re-subscribes; #syncTop. All devices must run >=0.20.0 (older ones strip ft). 153 tests. Planned next, not started: single «ملفي» profile feeding calculator/quiz/plan; hunger type gives tips only.

- v0.21.0: S.body = «ملفي» (may be partial, cleanBody); weight always = latest weights entry (prof()); quiz skips known age/sex/h/w/act; #calc collapses to #profBox; quizCard is «خطتي»; hunger quiz no longer proposes a plan. Icons reverted to the pre-v0.10 orange set (user prefers it, temporary until a new logo is chosen), loaded with ?v=o. 155 tests.

- v0.22.0: workout tab (#v-ex, EX list, ex/*.webp: pictures generated by the user with an image tool, original faceless character; two-pose alternation). S.wk[day]=ids, synced like wml, cleaned on import. 158 tests.

- v0.23.0: goalBar()/renderGoal(): start = oldest weigh-in, current = newest; #goalT and #goalW (replaces #twLine); target editable, refused if BMI<18.5, hidden when flagged. 160 tests.
