# QA Guide & Automated Checks

Every new game must pass the automated QA harness before it is published. The harness
encodes the repo's device/toddler QA requirements plus the publishing checklist, so a
new game cannot accidentally skip them.

## Quick start

```bash
python -m pip install -r qa/requirements.txt
python -m playwright install chromium

python qa/run_qa.py --list                  # show spec / legacy coverage
python qa/run_qa.py --game reindeer.html    # run one game
python qa/run_qa.py --all                   # run all specs + coverage gate (same as no args)
```

Useful flags:

- `--screenshots` — save PNGs to `qa/artifacts/<game>/` (ignored by git).
- `--verbose` — print Python tracebacks on failure.
- `--headed` — watch the browser while it runs.
- `--browser msedge|chrome|chromium` — force a browser; by default bundled Chromium is
  tried first, then installed Edge/Chrome. On this Windows machine Edge is used
  automatically when the bundled browser is not installed.
- `--fail-fast` — stop after the first failed scenario for a game.

Failures also save a `FAIL_<scenario>.png` screenshot in `qa/artifacts/<game>/`.

## What is checked automatically

The generic harness runs these scenarios for every game spec:

1. **Static publishing contract**
   - `games/<game>.html` exists.
   - `index.html` has a card linking to `./games/<game>.html`.
   - `README.md` mentions the game title.
   - `sw.js` declares `CACHE_NAME` and `ASSETS`, includes `./games/<game>.html`, and every
     asset listed in `ASSETS` exists on disk (this catches missing icons/assets that would
     break service-worker install and offline play).
2. **Layout & device matrix**
   - Viewports: 393×852 (iPhone 16 Pro, safe top 59 / bottom 34), 430×932 (safe 62/34),
     360×640, 320×568, 768×1024 tablet, and 852×393 landscape.
   - No horizontal/vertical scroll overflow; `html`/`body` lock scrolling.
   - Fixed full-screen `#bg` with `z-index: 0` and a visible background paint.
   - `<meta name="viewport">` includes `viewport-fit=cover` and zoom prevention;
     `touch-action: none` on `html`/`body`.
   - A portrait-first SVG scene `viewBox` (declared as `SCENE_VIEWBOX` in the spec).
   - Interactive `TARGETS`: inside the viewport, minimum tap size (`MIN_TARGET_PX`,
     default 44px; use 64px+ for toddlers), no pair overlaps, no overlap with exit, and on
     strict portrait viewports clear of the notch/home-indicator zones (or explicitly
     offset with `env(safe-area-inset-top/bottom)`).
   - Exit button: ≥44×44, `position: fixed`, z-index above all targets, topmost at its
     center (`elementFromPoint`), top/left use
     `calc(env(safe-area-inset-top|left, 0px) + 14px)`, and sits 14px from the edges when
     insets are 0.
3. **Hold-to-exit behavior**
   - Fresh touch page: a quick tap on the exit button does not leave the game.
   - Holding touch for 3 seconds does not navigate early and returns to the arcade.
   - Same 3-second hold check with a mouse.
4. **Gameplay** — runs the game-specific `gameplay(s)` function from
   `qa/games/<game>.py` against a fresh 393×852 mobile touch page. The spec should cover
   initial state, one-tap feedback, progress/completion, celebration, auto-reset/replay,
   rapid taps, and extra tap reactions.
5. **Service worker & offline play**
   - Loads `index.html`, waits for the service worker, verifies the active cache named in
     `sw.js` contains every `ASSETS` entry, clicks the game card, and confirms the game
     page is controlled by the service worker.
   - Goes offline, reloads the game, verifies it renders, runs `offline_smoke(s)`, and
     verifies the arcade index/card still loads offline.
6. **Clean runtime** — every scenario fails on page errors, `console.error` messages,
   or external network requests (anything not served from the local test server; external
   assets break offline play).
7. **Coverage gate** — `--all` requires every `games/*.html` to either have a spec in
   `qa/games/` or be listed in `qa/legacy_games.txt`. The legacy list is only for games
   published before the harness existed. **Never add a new game to the legacy list.**

## Adding QA for a new game

1. Build the game following the game contract:
   - Hold-to-exit `#exitBtn` top-left with safe-area insets and `z-index` above content;
     stop touch/mouse event propagation on it, and hold for 3 seconds to return to
     `../index.html`.
   - Portrait-first scene (e.g. `viewBox="0 0 600 1050"`), `viewport-fit=cover`,
     `touch-action: none`, fixed `#bg { position: fixed; inset: 0; z-index: 0; }` painting
     the sky/ground colors so iOS bottom safe areas are never white.
   - Big tap targets, instant visual + audio feedback, one-tap interactions, no lose
     states or reading required, auto-reset/replay. Unlock Web Audio on the first tap.
2. Create the spec by copying the template:

   ```bash
   cp qa/games/_template.py qa/games/my-game.py
   ```

   - Set `GAME`, `TITLE`, `SCENE_VIEWBOX`, `TARGETS`, and optionally `MIN_TARGET_PX`.
     `TARGETS` must list all interactive game elements; all visible matches are checked
     for size, viewport bounds, safe areas, and overlap. Keep selectors of nested elements
     out if their parent already represents the target (otherwise overlap checks fail).
   - Implement `gameplay(s)` — use `s.tap()`, `s.tap_xy()`, `s.wait()`, `s.center()`,
     `s.count()`, `s.visible_count()`, `s.evaluate()`, `s.check()`, `s.expect_eq()`.
     Assert real observable state (classes, pip/gift counts, positions, effects).
     Exercise rapid taps, celebration, auto-reset, a second replay cycle, and all extra
     reactions.
   - Implement `offline_smoke(s)` with a short tap + feedback assertion.
3. Publish/integrate the game:
   - Add its card to `index.html`.
   - Add a bullet with the exact `TITLE` to `README.md`.
   - Bump `CACHE_NAME` in `sw.js` and add `'./games/my-game.html'` to `ASSETS`.
   - Make sure every asset referenced by `sw.js` (and `manifest.json`, e.g. icons) exists.
4. Run the checks:

   ```bash
   python qa/run_qa.py --game my-game.html --screenshots --verbose
   python qa/run_qa.py --all
   ```

   Fix all failures and inspect screenshots in `qa/artifacts/my-game/` when tuning layout.
   A game is not considered done until `--all` reports `QA PASS`.

## One-prompt agent workflow (QA auto-fix loop)

QA must pass; it is the automated gate the agent iterates against, not a human step.
When asked to build a game and push when done, an agent should proceed end-to-end:

1. Build `games/<game>.html` and add `qa/games/<game>.py` (from `_template.py`).
2. Update `index.html`, `README.md`, and `sw.js` (bump `CACHE_NAME`, add the asset).
3. Run `python qa/run_qa.py --game <game>.html --screenshots --verbose`.
4. On failure, read the assertion/error, inspect `qa/artifacts/<game>/FAIL_*.png`, fix
   the game/spec/integration, and rerun. Repeat until the single-game check passes.
5. Run `python qa/run_qa.py --all` and keep fixing until it reports `QA PASS`.
6. Commit only the intended files (never `.opencode/` or `qa/artifacts/`).
7. If the user explicitly asked to push (e.g. "push to GitHub when done"), that is
   confirmation: push to `origin main` and report the commit/QA result. If push was not
   requested, stop after committing and ask.

Never weaken checks, delete assertions, or add a new game to `qa/legacy_games.txt` to
make QA pass. If a spec assertion itself is wrong, fix the spec to assert the intended
real behavior — not to hide a bug.

## Continuous integration

`.github/workflows/qa.yml` installs Python + Chromium and runs
`python qa/run_qa.py --all` on pushes and pull requests. It uploads failure
screenshots as a workflow artifact. A new `games/*.html` without a QA spec, or any
failed check, makes the workflow exit non-zero and shows a red check.

A failed workflow does not by itself undo a push or prevent GitHub Pages from
publishing when Pages builds directly from `main`. For a hard gate, enable branch
protection on `main` and require the `Game QA / qa` status check before merging;
avoid pushing directly to `main` while checks are red.

## Files

- `qa/run_qa.py` — CLI entry point.
- `qa/qa_core.py` — shared config, local server, browser launch, helpers.
- `qa/qa_contract.py` — static publishing checks, browser contract probe, layout checks.
- `qa/qa_play.py` — exit/hold, gameplay, offline scenarios and runner.
- `qa/games/<game>.py` — per-game metadata + gameplay/offline spec.
- `qa/games/_template.py` — copy this for new specs.
- `qa/legacy_games.txt` — pre-harness games exempt from spec coverage only.
- `qa/artifacts/` — local screenshots (gitignored).
