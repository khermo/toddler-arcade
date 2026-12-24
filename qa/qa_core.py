"""Core helpers for the Toddler Arcade QA harness (see QA.md)."""
from __future__ import annotations

import functools
import http.server
import importlib.util
import socketserver
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
QA_DIR = Path(__file__).resolve().parent
GAMES_DIR = ROOT / "games"
SPECS_DIR = QA_DIR / "games"
LEGACY_FILE = QA_DIR / "legacy_games.txt"
ARTIFACTS_DIR = QA_DIR / "artifacts"

PRIMARY_VIEWPORT: dict[str, Any] = {
    "name": "iphone16pro",
    "width": 393,
    "height": 852,
    "safe_top": 59,
    "safe_bottom": 34,
    "strict_safe": True,
    "strict_overlap": True,
}

VIEWPORTS: list[dict[str, Any]] = [
    PRIMARY_VIEWPORT,
    {"name": "iphone16promax", "width": 430, "height": 932, "safe_top": 62, "safe_bottom": 34, "strict_safe": True, "strict_overlap": True},
    {"name": "phone360x640", "width": 360, "height": 640, "safe_top": 0, "safe_bottom": 0, "strict_safe": True, "strict_overlap": True},
    {"name": "iphone_se", "width": 320, "height": 568, "safe_top": 0, "safe_bottom": 0, "strict_safe": True, "strict_overlap": True},
    {"name": "tablet", "width": 768, "height": 1024, "safe_top": 0, "safe_bottom": 0, "strict_safe": True, "strict_overlap": True},
    {"name": "landscape", "width": 852, "height": 393, "safe_top": 0, "safe_bottom": 0, "strict_safe": False, "strict_overlap": False},
]


class QAError(AssertionError):
    """A human-readable QA failure."""


@dataclass
class RunOptions:
    screenshots: bool = False
    headed: bool = False
    browser: str | None = None
    fail_fast: bool = False
    verbose: bool = False


@dataclass
class CheckResult:
    scenario: str
    ok: bool
    seconds: float
    error: str = ""


class Checker:
    """Collects assertions; raises QAError with a helpful message on failure."""

    def __init__(self) -> None:
        self.passed = 0

    def check(self, condition: Any, message: str) -> None:
        if not condition:
            raise QAError(message)
        self.passed += 1

    # Short alias used in game specs.
    expect = check

    def expect_eq(self, actual: Any, expected: Any, label: str) -> None:
        self.check(actual == expected, f"{label}: expected {expected!r}, got {actual!r}")


class Session(Checker):
    """Per-page helper passed to each game's gameplay/offline_smoke spec."""

    def __init__(self, page: Any, base_url: str, spec: Any, artifacts_dir: Path, screenshots: bool) -> None:
        super().__init__()
        self.page = page
        self.base_url = base_url
        self.spec = spec
        self.artifacts_dir = artifacts_dir
        self.screenshots = screenshots

    def count(self, selector: str) -> int:
        return self.page.locator(selector).count()

    def visible_count(self, selector: str) -> int:
        return int(self.page.evaluate(
            """(sel) => [...document.querySelectorAll(sel)].filter(el => {
                const r = el.getBoundingClientRect();
                const s = getComputedStyle(el);
                return r.width > 0 && r.height > 0 && s.display !== 'none'
                    && s.visibility !== 'hidden' && parseFloat(s.opacity) > 0.05;
            }).length""",
            selector,
        ))

    def center(self, selector: str, index: int = 0) -> tuple[float, float]:
        loc = self.page.locator(selector)
        if loc.count() <= index:
            raise QAError(f"{selector}[{index}] not found (only {loc.count()} match(es))")
        box = loc.nth(index).bounding_box()
        if not box:
            raise QAError(f"{selector}[{index}] has no visible bounding box")
        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def tap(self, selector: str, index: int = 0) -> tuple[float, float]:
        x, y = self.center(selector, index)
        self.page.touchscreen.tap(x, y)
        return x, y

    def tap_xy(self, x: float, y: float) -> None:
        self.page.touchscreen.tap(x, y)

    def click(self, selector: str, index: int = 0) -> None:
        self.page.locator(selector).nth(index).click()

    def wait(self, ms: int) -> None:
        self.page.wait_for_timeout(ms)

    def evaluate(self, expression: str, arg: Any = None) -> Any:
        return self.page.evaluate(expression, arg)

    def screenshot(self, name: str) -> Path | None:
        try:
            self.artifacts_dir.mkdir(parents=True, exist_ok=True)
            path = self.artifacts_dir / f"{name}.png"
            self.page.screenshot(path=str(path))
            return path
        except Exception:
            return None


class Scenario:
    """Fresh browser context + page with console/page-error/request tracking."""

    def __init__(
        self,
        browser: Any,
        base_url: str,
        spec: Any,
        opts: RunOptions,
        name: str,
        viewport: dict[str, Any] | None = None,
        *,
        mobile: bool = True,
        touch: bool = True,
        dpr: float = 2,
    ) -> None:
        self.browser = browser
        self.base_url = base_url
        self.spec = spec
        self.opts = opts
        self.name = name
        self.viewport = viewport or PRIMARY_VIEWPORT
        self.mobile = mobile
        self.touch = touch
        self.dpr = dpr
        self.errors: list[str] = []
        self.external: list[str] = []
        self.ctx: Any = None
        self.page: Any = None
        self.s: Session | None = None
        self.game_url = f"{base_url}/games/{spec.GAME}"

    def __enter__(self) -> "Scenario":
        self.ctx = self.browser.new_context(
            viewport={"width": self.viewport["width"], "height": self.viewport["height"]},
            device_scale_factor=self.dpr,
            is_mobile=self.mobile,
            has_touch=self.touch,
        )
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(6000)
        self.page.on("pageerror", lambda exc: self.errors.append(f"pageerror: {exc}"))
        self.page.on("console", self._on_console)
        self.page.on("request", self._on_request)
        game_stem = Path(self.spec.GAME).stem
        self.s = Session(self.page, self.base_url, self.spec, ARTIFACTS_DIR / game_stem, self.opts.screenshots)
        return self

    def _on_console(self, msg: Any) -> None:
        if msg.type == "error":
            self.errors.append(f"console.error: {msg.text}")

    def _on_request(self, req: Any) -> None:
        url = req.url
        if url.startswith(("data:", "blob:", "about:", "file:", "chrome-extension:")):
            return
        if url == self.base_url or url.startswith(self.base_url + "/"):
            return
        self.external.append(url)

    def check_clean(self) -> None:
        parts = []
        if self.errors:
            parts.append("browser errors: " + "; ".join(self.errors[:5]))
        if self.external:
            parts.append("external requests (breaks offline play): " + ", ".join(self.external[:5]))
        if parts:
            raise QAError(" | ".join(parts))

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        if exc_type is not None and self.s is not None and self.page is not None:
            self.s.screenshot(f"FAIL_{self.name}")
        try:
            if self.ctx is not None:
                self.ctx.close()
        except Exception:
            pass
        return False


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()


class _RepoServer:
    def __enter__(self) -> str:
        handler = functools.partial(_QuietHandler, directory=str(ROOT))
        self.server = _ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, *args: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


def serve_repo() -> _RepoServer:
    """Serve the repository over localhost (needed for service-worker tests)."""
    return _RepoServer()


def launch_browser(playwright: Any, opts: RunOptions) -> Any:
    """Launch Chromium, falling back to installed Edge/Chrome when bundled is absent."""
    attempts: list[dict[str, Any]] = []
    if opts.browser:
        key = opts.browser.lower()
        attempts.append({} if key == "chromium" else {"channel": key})
    else:
        attempts.append({})
        attempts.append({"channel": "msedge"})
        attempts.append({"channel": "chrome"})
        for candidate in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ):
            if Path(candidate).exists():
                attempts.append({"executable_path": candidate})
    seen: set[str] = set()
    last_error: Exception | None = None
    for kwargs in attempts:
        marker = str(kwargs)
        if marker in seen:
            continue
        seen.add(marker)
        try:
            return playwright.chromium.launch(headless=not opts.headed, **kwargs)
        except Exception as exc:  # try the next browser source
            last_error = exc
    raise QAError(
        "Could not launch a Chromium browser. Run 'python -m playwright install chromium' "
        f"or pass --browser msedge / --browser chrome. Last error: {last_error}"
    )


def _spec_module(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location("qa_spec_" + path.stem.replace("-", "_"), path)
    if spec is None or spec.loader is None:
        raise QAError(f"Could not load QA spec {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not getattr(mod, "GAME", None):
        raise QAError(f"{path.name}: GAME must be set to the game filename (e.g. 'my-game.html')")
    if not callable(getattr(mod, "gameplay", None)):
        raise QAError(f"{path.name}: gameplay(session) function is required")
    if not getattr(mod, "TARGETS", None):
        raise QAError(f"{path.name}: TARGETS must list at least one interactive selector")
    return mod


def discover_specs() -> dict[str, tuple[Path, Any]]:
    specs: dict[str, tuple[Path, Any]] = {}
    if not SPECS_DIR.exists():
        return specs
    for path in sorted(SPECS_DIR.glob("*.py")):
        if path.name.startswith("_"):
            continue
        mod = _spec_module(path)
        game = str(mod.GAME)
        if game in specs:
            raise QAError(f"Duplicate QA specs for {game}: {specs[game][0].name} and {path.name}")
        specs[game] = (path, mod)
    return specs


def read_legacy() -> set[str]:
    if not LEGACY_FILE.exists():
        return set()
    out: set[str] = set()
    for raw in LEGACY_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            out.add(Path(line).name)
    return out


def coverage_issues(specs: dict[str, tuple[Path, Any]]) -> list[str]:
    games = sorted(p.name for p in GAMES_DIR.glob("*.html"))
    spec_games = set(specs)
    legacy = read_legacy()
    issues: list[str] = []
    for game in games:
        if game not in spec_games and game not in legacy:
            stem = Path(game).stem
            issues.append(
                f"games/{game} has no QA spec: copy qa/games/_template.py to qa/games/{stem}.py "
                "(never add new games to qa/legacy_games.txt)"
            )
    for game in sorted(spec_games - set(games)):
        issues.append(f"qa spec for {game} exists but games/{game} is missing")
    for game in sorted(spec_games & legacy):
        issues.append(f"{game} has a QA spec; remove it from qa/legacy_games.txt")
    for game in sorted(legacy - set(games)):
        issues.append(f"{game} is listed in qa/legacy_games.txt but games/{game} does not exist")
    return issues


def wait_for_arcade(page: Any, timeout_ms: int = 2500) -> bool:
    deadline = time.time() + timeout_ms / 1000.0
    while time.time() < deadline:
        if urlparse(page.url).path in ("/", "/index.html"):
            return True
        try:
            page.wait_for_timeout(100)
        except Exception:
            pass
    return urlparse(page.url).path in ("/", "/index.html")
