"""QA spec template for a new Toddler Arcade game.

Copy this file to qa/games/<your-game-stem>.py (without the leading underscore),
fill in the metadata, and implement gameplay(s). The generic harness automatically
checks layout/viewports, #bg, safe-area exit button hold-to-exit, publishing files,
service-worker cache/offline reload, console errors, and external requests.

Run your game only:
    python qa/run_qa.py --game your-game.html --screenshots --verbose
Run everything:
    python qa/run_qa.py --all
"""
from __future__ import annotations

GAME = "your-game.html"          # filename inside games/
TITLE = "Your Game Title"        # must match <title> and appear in README.md
SCENE_VIEWBOX = "0 0 600 1050"   # portrait-first viewBox of your scene SVG
TARGETS = [".target"]            # selectors for interactive tap targets (checked for overlap/size/safe areas)
MIN_TARGET_PX = 64               # optional; default is 44 (fail threshold)
# EXIT_SELECTOR = "#exitBtn"     # optional override (keep the #exitBtn convention)
# SCENE_SELECTOR = "#scene"      # optional documentation of the SVG scene element
# README_KEYWORD = "Your Game"   # optional if README text differs from TITLE


def gameplay(s):
    """Exercise the real game loop on a fresh 393x852 touch page.

    `s` is qa.qa_core.Session. Useful helpers:
      s.tap(selector, index=0) / s.tap_xy(x, y)
      s.center(selector, index=0) -> (x, y)
      s.page (Playwright Page), s.wait(ms), s.evaluate(js)
      s.count(selector), s.visible_count(selector)
      s.check(condition, "message"), s.expect_eq(actual, expected, "label")
      s.screenshot("name")
    Cover: initial state, core one-tap feedback, completion/celebration,
    auto-reset/replay, rapid taps, and any extra tap reactions.
    """
    raise NotImplementedError("Describe and assert this game's core interactions")


def offline_smoke(s):
    """Optional short interaction check while loaded offline via the service worker."""
    raise NotImplementedError("Tap one target and assert its feedback while offline")
