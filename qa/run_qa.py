#!/usr/bin/env python3
"""Run automated Toddler Arcade QA checks. Full instructions: QA.md."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
QA_DIR = Path(__file__).resolve().parent
if str(QA_DIR) not in sys.path:
    sys.path.insert(0, str(QA_DIR))

from playwright.sync_api import sync_playwright  # noqa: E402

import qa_core as core  # noqa: E402
from qa_play import run_game  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Automated QA for Toddler Arcade games.")
    parser.add_argument("--game", metavar="FILE", help="Run one game by filename (e.g. reindeer.html or reindeer)")
    parser.add_argument("--all", action="store_true", help="Run every spec and verify all games are covered (default)")
    parser.add_argument("--list", action="store_true", help="List coverage (spec / legacy / missing) and exit")
    parser.add_argument("--screenshots", action="store_true", help="Save screenshots to qa/artifacts/<game>/")
    parser.add_argument("--headed", action="store_true", help="Show the browser window while testing")
    parser.add_argument("--browser", choices=["chromium", "msedge", "chrome"], help="Browser to use (default: auto)")
    parser.add_argument("--fail-fast", action="store_true", help="Stop a game's remaining scenarios after first failure")
    parser.add_argument("--verbose", action="store_true", help="Print tracebacks for failures")
    return parser.parse_args(argv)


def print_listing() -> int:
    specs = core.discover_specs()
    legacy = core.read_legacy()
    for game in sorted(p.name for p in core.GAMES_DIR.glob("*.html")):
        status = "spec" if game in specs else ("legacy" if game in legacy else "NO SPEC")
        print(f"{status:8} games/{game}")
    issues = core.coverage_issues(specs)
    for issue in issues:
        print(f"coverage: {issue}")
    return 0 if not issues else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list:
        return print_listing()

    try:
        specs = core.discover_specs()
    except Exception as exc:
        print(f"QA FAIL: could not load specs: {exc}")
        return 1

    selected: dict[str, tuple[Path, object]] = {}
    if args.game:
        name = Path(args.game).name
        if not name.endswith(".html"):
            name += ".html"
        if name not in specs:
            print(f"QA FAIL: no QA spec found for {name}")
            print("Create one from qa/games/_template.py; see QA.md.")
            return 1
        selected[name] = specs[name]
    else:
        issues = core.coverage_issues(specs)
        if issues:
            print("QA coverage check failed:")
            for issue in issues:
                print(f"  - {issue}")
            return 1
        selected = dict(specs)

    if not selected:
        print("QA FAIL: no game specs found in qa/games/")
        return 1

    opts = core.RunOptions(
        screenshots=args.screenshots,
        headed=args.headed,
        browser=args.browser,
        fail_fast=args.fail_fast,
        verbose=args.verbose,
    )

    started_all = time.time()
    failed_games = 0
    pass_count = 0
    fail_count = 0
    try:
        with core.serve_repo() as base_url:
            with sync_playwright() as playwright:
                browser = core.launch_browser(playwright, opts)
                try:
                    for game, (path, spec) in selected.items():
                        title = getattr(spec, "TITLE", game)
                        print(f"\n{title} ({game}) - {path.name}")
                        results = run_game(browser, base_url, path, spec, opts)
                        game_failed = [r for r in results if not r.ok]
                        pass_count += len(results) - len(game_failed)
                        fail_count += len(game_failed)
                        if game_failed:
                            failed_games += 1
                finally:
                    browser.close()
    except Exception as exc:
        print(f"\nQA FAIL: {exc}")
        if opts.verbose:
            import traceback

            traceback.print_exc()
        return 1

    elapsed = time.time() - started_all
    total = pass_count + fail_count
    if fail_count == 0:
        print(f"\nQA PASS: {pass_count} scenarios across {len(selected)} game(s) in {elapsed:.1f}s")
        return 0
    print(f"\nQA FAIL: {fail_count} of {total} scenarios failed in {elapsed:.1f}s")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
