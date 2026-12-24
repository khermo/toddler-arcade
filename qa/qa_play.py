"""Browser scenarios (exit/hold, gameplay, offline PWA) and per-game runner."""
from __future__ import annotations

import re
import time
import traceback
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from qa_core import (
    CheckResult,
    QAError,
    RunOptions,
    Scenario,
    VIEWPORTS,
    wait_for_arcade,
)
from qa_contract import run_layout_scenario, run_static_checks


def _exit_touch_scenario(browser: Any, base_url: str, spec: Any, opts: RunOptions) -> None:
    exit_sel = getattr(spec, "EXIT_SELECTOR", "#exitBtn")
    with Scenario(browser, base_url, spec, opts, name="exit_touch", mobile=True, touch=True) as sc:
        page, s = sc.page, sc.s
        page.goto(sc.game_url, wait_until="load")
        page.wait_for_timeout(400)
        ex, ey = s.center(exit_sel)

        # A quick tap must not exit or trigger game content behind the button.
        page.touchscreen.tap(ex, ey)
        page.wait_for_timeout(300)
        s.check(urlparse(page.url).path.startswith("/games/"), "a quick tap on the exit button should not leave the game")

        # Holding for 3 seconds must return to the arcade.
        cdp = sc.ctx.new_cdp_session(page)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": ex, "y": ey, "id": 1}]})
        page.wait_for_timeout(1000)
        s.check(urlparse(page.url).path.startswith("/games/"), "exit button navigates before the 3-second hold completes")
        page.wait_for_timeout(2500)
        try:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        except Exception:
            pass
        s.check(wait_for_arcade(page), f"holding the exit button for 3s did not return to the arcade (url={page.url})")
        sc.check_clean()


def _exit_mouse_scenario(browser: Any, base_url: str, spec: Any, opts: RunOptions) -> None:
    exit_sel = getattr(spec, "EXIT_SELECTOR", "#exitBtn")
    with Scenario(browser, base_url, spec, opts, name="exit_mouse", mobile=False, touch=False, dpr=1) as sc:
        page, s = sc.page, sc.s
        page.goto(sc.game_url, wait_until="load")
        page.wait_for_timeout(400)
        ex, ey = s.center(exit_sel)
        page.mouse.move(ex, ey)
        page.mouse.down()
        page.wait_for_timeout(1000)
        s.check(urlparse(page.url).path.startswith("/games/"), "exit button navigates before the 3-second hold completes (mouse)")
        page.wait_for_timeout(2500)
        s.check(wait_for_arcade(page), f"holding the exit button with a mouse for 3s did not return to the arcade (url={page.url})")
        try:
            page.mouse.up()
        except Exception:
            pass
        sc.check_clean()


def _gameplay_scenario(browser: Any, base_url: str, spec: Any, opts: RunOptions) -> None:
    with Scenario(browser, base_url, spec, opts, name="gameplay", mobile=True, touch=True) as sc:
        page = sc.page
        page.goto(sc.game_url, wait_until="load")
        page.wait_for_timeout(450)
        spec.gameplay(sc.s)
        sc.check_clean()


def _normalize_asset(asset: str) -> str:
    if asset in ("./", "."):
        return "/"
    rel = asset[2:] if asset.startswith("./") else asset
    return "/" + rel.lstrip("/")


def _offline_scenario(browser: Any, base_url: str, spec: Any, opts: RunOptions) -> None:
    from qa_core import ROOT

    sw_text = (ROOT / "sw.js").read_text(encoding="utf-8")
    cache_match = re.search(r"const\s+CACHE_NAME\s*=\s*['\"]([^'\"]+)['\"]", sw_text)
    assets_match = re.search(r"const\s+ASSETS\s*=\s*\[(.*?)\];", sw_text, re.S)
    if not cache_match or not assets_match:
        raise QAError("sw.js must declare CACHE_NAME and ASSETS")
    cache_name = cache_match.group(1)
    assets = re.findall(r"['\"]([^'\"]+)['\"]", assets_match.group(1))
    expected = sorted({_normalize_asset(a) for a in assets})
    card_selector = f'a[href="./games/{spec.GAME}"]'
    exit_sel = getattr(spec, "EXIT_SELECTOR", "#exitBtn")

    with Scenario(browser, base_url, spec, opts, name="offline", mobile=True, touch=True) as sc:
        page, s = sc.page, sc.s
        page.goto(base_url + "/index.html", wait_until="load")
        page.wait_for_function(
            "() => navigator.serviceWorker && navigator.serviceWorker.ready.then(r => !!r.active)",
            timeout=15000,
        )
        page.wait_for_timeout(600)
        if not page.evaluate("() => !!navigator.serviceWorker.controller"):
            page.reload(wait_until="load")
            page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=6000)
            page.wait_for_timeout(300)
        s.check(page.evaluate("() => !!navigator.serviceWorker.controller"), "arcade index is not controlled by the service worker")
        s.check(page.locator(card_selector).count() >= 1, f"index.html has no visible card link {card_selector}")

        cache_info = page.evaluate(
            """async () => {
                const names = await caches.keys();
                const out = {};
                for (const n of names) {
                    const c = await caches.open(n);
                    out[n] = (await c.keys()).map(req => new URL(req.url).pathname);
                }
                return out;
            }"""
        )
        s.check(cache_name in cache_info, f"service worker cache {cache_name!r} not found (found {list(cache_info)})")
        cached = sorted(set(cache_info.get(cache_name, [])))
        missing = [path for path in expected if path not in cached]
        s.check(not missing, f"service worker cache missing {', '.join(missing)} (cached: {', '.join(cached)})")
        s.check(f"/games/{spec.GAME}" in cached, f"service worker cache does not contain /games/{spec.GAME}")

        page.locator(card_selector).first.click()
        page.wait_for_load_state("load")
        page.wait_for_timeout(450)
        s.check(urlparse(page.url).path.endswith(f"/games/{spec.GAME}"), f"clicking the arcade card did not open the game (url={page.url})")
        title = getattr(spec, "TITLE", None)
        if title:
            s.check(page.title().strip() == title, f"game title mismatch after card click: {page.title()!r}")
        s.check(page.evaluate("() => !!navigator.serviceWorker.controller"), "game page is not controlled by the service worker before going offline")

        try:
            sc.ctx.set_offline(True)
            page.reload(wait_until="load")
            page.wait_for_timeout(450)
            s.check(page.locator(exit_sel).count() >= 1, "game did not render after offline reload")
            if title:
                s.check(page.title().strip() == title, f"offline game title mismatch: {page.title()!r}")
            offline_smoke = getattr(spec, "offline_smoke", None)
            if callable(offline_smoke):
                offline_smoke(s)

            page.goto(base_url + "/index.html", wait_until="load")
            page.wait_for_timeout(300)
            s.check(page.locator(card_selector).count() >= 1, "arcade index/card did not load offline")
        finally:
            try:
                sc.ctx.set_offline(False)
            except Exception:
                pass
        sc.check_clean()


def run_game(
    browser: Any,
    base_url: str,
    spec_path: Path,
    spec: Any,
    opts: RunOptions,
) -> list[CheckResult]:
    results: list[CheckResult] = []

    def run(name: str, fn: Callable[[], Any]) -> bool:
        started = time.time()
        try:
            fn()
        except Exception as exc:
            seconds = time.time() - started
            message = str(exc).strip() or exc.__class__.__name__
            results.append(CheckResult(name, False, seconds, message))
            print(f"  [FAIL] {name} ({seconds:.2f}s): {message.splitlines()[0]}")
            if opts.verbose:
                traceback.print_exc()
            return False
        seconds = time.time() - started
        results.append(CheckResult(name, True, seconds))
        print(f"  [PASS] {name} ({seconds:.2f}s)")
        return True

    steps: list[tuple[str, Callable[[], Any]]] = [
        ("static publishing contract", lambda: run_static_checks(spec)),
    ]
    for viewport in VIEWPORTS:
        vp = viewport
        steps.append(
            (
                f"layout {vp['name']} ({vp['width']}x{vp['height']})",
                lambda vp=vp: run_layout_scenario(browser, base_url, spec, opts, vp),
            )
        )
    steps.extend(
        [
            ("exit hold-to-leave (touch)", lambda: _exit_touch_scenario(browser, base_url, spec, opts)),
            ("exit hold-to-leave (mouse)", lambda: _exit_mouse_scenario(browser, base_url, spec, opts)),
            ("gameplay flow", lambda: _gameplay_scenario(browser, base_url, spec, opts)),
            ("service worker + offline play", lambda: _offline_scenario(browser, base_url, spec, opts)),
        ]
    )

    for name, fn in steps:
        ok = run(name, fn)
        if not ok and opts.fail_fast:
            break
    return results
