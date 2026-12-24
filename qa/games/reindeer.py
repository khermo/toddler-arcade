"""QA spec for Reindeer Bells (games/reindeer.html).

Run: python qa/run_qa.py --game reindeer.html
See QA.md for the full generic checks and how to write a spec for a new game.
"""
from __future__ import annotations

GAME = "reindeer.html"
TITLE = "Reindeer Bells"
SCENE_VIEWBOX = "0 0 600 1050"
TARGETS = [".bell", "#moon", "#rudy"]
MIN_TARGET_PX = 64


def _state(s):
    return {
        "pips": s.count("#pips .on"),
        "gifts": s.count("#giftLayer .gift.show"),
        "flying": bool(s.evaluate("() => document.getElementById('rudy').classList.contains('fly')")),
    }


def _rudy_box(s):
    box = s.page.locator("#rudy").bounding_box()
    s.check(box is not None, "Rudy should have a visible bounding box")
    return box


def gameplay(s):
    # --- Initial state ---
    s.expect_eq(s.visible_count(".bell"), 5, "initial visible bells")
    s.expect_eq(s.count("#pips span"), 5, "star pip slots")
    s.expect_eq(s.count("#giftLayer .gift"), 5, "gift slots")
    s.expect_eq(_state(s), {"pips": 0, "gifts": 0, "flying": False}, "initial state")
    home = _rudy_box(s)

    # --- Extra reactions (moon, nose boop, sleigh jingle, sky sparkles) ---
    before_fx = s.visible_count("#fx > *")
    s.tap("#moon")
    s.wait(140)
    s.check(bool(s.evaluate("() => document.getElementById('moon').classList.contains('happy')")), "tapping the moon should make it smile")
    s.check(s.visible_count("#fx > *") > before_fx, "tapping the moon should spawn sparkles")
    s.wait(900)

    box = _rudy_box(s)
    s.tap_xy(box["x"] + box["width"] * 0.82, box["y"] + box["height"] * 0.45)
    s.wait(140)
    rudy_classes = s.evaluate("() => [...document.getElementById('rudy').classList]")
    s.check("boop" in rudy_classes and "hop" in rudy_classes, "tapping Rudy's nose should boop and hop")
    s.wait(600)

    box = _rudy_box(s)
    s.tap_xy(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.72)
    s.wait(140)
    s.check(bool(s.evaluate("() => document.getElementById('rudy').classList.contains('sleigh-jingle')")), "tapping the sleigh should jingle it")
    s.wait(600)

    before_fx = s.visible_count("#fx > *")
    s.tap_xy(196, 477)  # open sky between bells and Rudy at 393x852
    s.wait(140)
    s.check(s.visible_count("#fx > *") > before_fx, "tapping open sky should spawn sparkles")

    # --- Collect three bells with normal pacing ---
    for i in range(3):
        s.tap(".bell", i)
        s.wait(700)
        s.expect_eq(_state(s), {"pips": i + 1, "gifts": i + 1, "flying": False}, f"after bell {i + 1}")

    # --- Rapidly tap the last two bells; five bells must trigger celebration ---
    s.tap(".bell", 3)
    s.wait(110)
    s.tap(".bell", 4)
    s.wait(650)
    s.expect_eq(
        {"pips": s.count("#pips .on"), "gifts": s.count("#giftLayer .gift.show")},
        {"pips": 5, "gifts": 5},
        "five bells fill all pips and gifts",
    )
    s.wait(500)  # celebration starts 1050ms after the fifth bell
    s.check(bool(s.evaluate("() => document.getElementById('rudy').classList.contains('fly')")), "five bells should launch Rudy's flight")
    s.wait(350)
    s.check(s.visible_count(".trail") > 0, "flight should leave a star trail")
    s.check(s.count("#fx .confetti") > 0, "celebration should burst confetti")

    # Taps during celebration must not break the cycle or reset early.
    s.tap("#moon")
    box = _rudy_box(s)
    s.tap_xy(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    s.tap_xy(196, 477)
    s.wait(300)
    s.check(_state(s)["flying"], "celebration flight should continue through extra taps")

    # Auto-reset after the 2.8s flight.
    s.wait(2900)
    s.expect_eq(_state(s), {"pips": 0, "gifts": 0, "flying": False}, "celebration auto-reset")
    ended = _rudy_box(s)
    s.check(
        abs(ended["x"] - home["x"]) <= 2 and abs(ended["y"] - home["y"]) <= 2,
        f"Rudy should return home after the flight (home={home}, ended={ended})",
    )

    # --- Second cycle with five fast taps (replay + overlapping flight timers) ---
    for i in range(5):
        s.tap(".bell", i)
        s.wait(110)
    s.wait(700)
    s.expect_eq(
        {"pips": s.count("#pips .on"), "gifts": s.count("#giftLayer .gift.show")},
        {"pips": 5, "gifts": 5},
        "rapid five-bell replay",
    )
    s.wait(550)
    s.check(_state(s)["flying"], "replay should launch the celebration flight")
    s.wait(3000)
    s.expect_eq(_state(s), {"pips": 0, "gifts": 0, "flying": False}, "replay auto-reset")

    # --- Mouse click smoke test (desktop/pointer users) ---
    x, y = s.center(".bell", 0)
    s.page.mouse.click(x, y)
    s.wait(650)
    s.expect_eq(_state(s), {"pips": 1, "gifts": 1, "flying": False}, "mouse click on a bell")


def offline_smoke(s):
    s.expect_eq(s.visible_count(".bell"), 5, "offline bells")
    s.tap(".bell", 0)
    s.wait(650)
    s.expect_eq(_state(s), {"pips": 1, "gifts": 1, "flying": False}, "offline bell tap")
