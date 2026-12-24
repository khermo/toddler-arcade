# Project & Agent Rules

This is a public repository. Contributions and AI agents must follow these rules.

## Contribution Rules

- Only push when the user explicitly asks to push in their request (for example, "push to GitHub when done"). That explicit request counts as confirmation: once QA passes, commit and push without asking again. If pushing was not explicitly requested, ask before pushing.
- Never bypass QA to unblock a push.
- Keep tool calls minimal: never read or edit more than 2 files in a single turn.
- Do not scan or search the repository unless the exact filename is unknown.
- When updating multiple games, edit ONE file first, verify it, and stop for user confirmation before touching other files.
- When publishing a new game or changing offline-cached assets, update README.md, sw.js, and index.html.
- Do not commit personal editor/agent configuration (for example `.opencode/`) or local QA output (`qa/artifacts/`).

## QA & Device Requirements (verify before declaring any game done)

1. **Exit/lock button usability:** Every game must have a hold-to-exit button that is always tappable. Position it with safe-area insets (`top: calc(env(safe-area-inset-top, 0px) + 14px)`, same for left) so it never sits under the iPhone notch/Dynamic Island, keep it above game content (z-index), and stop event propagation on its touch handlers so the game doesn't swallow taps.
2. **iPhone vertical fullscreen optimization:** Target device is a 6.3" portrait phone (iPhone 16 Pro class, ~19.5:9). Scenes must use a portrait-first viewBox (e.g. 600x1050), interactive elements must stay within thumb reach and clear of safe-area/home-indicator zones, and every game MUST include a fixed full-screen backdrop layer (`#bg { position: fixed; inset: 0; z-index: 0; }`) matching the scene's sky/ground colors — a plain body background does NOT paint the bottom safe-area region in iOS home-screen web apps (white bar bug; see games/eggs.html for the working pattern). Add `viewport-fit=cover` and prevent zoom/scroll (`touch-action: none`).
3. **Toddler appropriateness:** All games must be simple one-tap interactions with big tap targets, instant visual + audio feedback, no text required to play, no lose states or punishment, and auto-advance/replay (no buttons a toddler must find). When adding a game, confirm it fits this standard before implementing.

## Automated QA (required for every new game)

- Follow `QA.md` and the existing example spec `qa/games/reindeer.py`.
- Every new game MUST ship with a spec in `qa/games/<game-stem>.py` (copy `qa/games/_template.py`), and MUST NOT be added to `qa/legacy_games.txt`.
- Before declaring any new game or update done, run `python qa/run_qa.py --game <file>.html --screenshots --verbose` and then `python qa/run_qa.py --all`; both must report `QA PASS`. Inspect `qa/artifacts/<game>/` screenshots when changing layout.
- QA is a hard release gate, not a human checkpoint: when a check fails, diagnose and fix the game/spec/integration and rerun the failing scenario and `python qa/run_qa.py --all` autonomously until it reports `QA PASS`. Do not ask the user to debug QA failures, weaken tests, delete checks, or add a new game to `qa/legacy_games.txt` to get green.
- End-to-end one-prompt flow for "Build X game, push to GitHub when done": build `games/x.html`, add `qa/games/x.py`, update `index.html`, `README.md`, and `sw.js`, loop QA until `python qa/run_qa.py --all` reports `QA PASS`, inspect screenshots, commit only intended files, and push `main` without asking again. Report the commit and QA result after pushing.
- CI (`.github/workflows/qa.yml`) runs `python qa/run_qa.py --all` on pushes/PRs; a new game without a spec or with failing checks makes the workflow fail. Enable branch protection requiring the `Game QA / qa` check on `main` if you want CI to block merges/direct pushes.
- See `QA.md` for all automatic checks (layout across viewports, `#bg`, safe-area exit hold-to-leave touch+mouse, gameplay spec, service-worker/offline play, console errors, publishing files).
