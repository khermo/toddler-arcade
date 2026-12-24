"""Static publishing checks, browser contract/layout checks, and shared JS probe."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from qa_core import (
    ARTIFACTS_DIR,
    GAMES_DIR,
    PRIMARY_VIEWPORT,
    QAError,
    ROOT,
    Scenario,
    RunOptions,
    Session,
    VIEWPORTS,
)

CONTRACT_JS = r"""
(arg) => {
  const rules = [];
  const collect = list => {
    for (const rule of list) {
      if (rule.cssRules && rule.cssRules.length) {
        try { collect(rule.cssRules); } catch (_) {}
      }
      if (rule.selectorText && rule.style) rules.push(rule);
    }
  };
  for (const sheet of document.styleSheets) {
    try { collect(sheet.cssRules); } catch (_) {}
  }
  const propValues = (el, prop) => {
    const vals = [];
    for (const rule of rules) {
      let matches = false;
      try { matches = el.matches(rule.selectorText); } catch (_) {}
      if (!matches) continue;
      const v = rule.style.getPropertyValue(prop);
      if (v) vals.push(v);
    }
    const inline = el.style.getPropertyValue(prop);
    if (inline) vals.push(inline);
    return vals;
  };
  const uses = (el, prop, needle) => propValues(el, prop).some(v => v.includes(needle));
  const rectOf = el => {
    const r = el.getBoundingClientRect();
    return {x:r.x, y:r.y, left:r.left, top:r.top, right:r.right, bottom:r.bottom, width:r.width, height:r.height};
  };
  const isVisible = el => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.display !== 'none'
      && s.visibility !== 'hidden' && parseFloat(s.opacity) > 0.05;
  };
  const meta = document.querySelector('meta[name="viewport"]');
  const bg = document.querySelector('#bg');
  const bgStyle = bg ? getComputedStyle(bg) : null;
  const exit = document.querySelector(arg.exit);
  const exitStyle = exit ? getComputedStyle(exit) : null;
  let exitTopmost = false;
  let exitHit = null;
  if (exit) {
    const r = exit.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    exitTopmost = !!hit && (hit === exit || exit.contains(hit));
    exitHit = hit ? (hit.id ? '#' + hit.id : hit.tagName.toLowerCase()) : null;
  }
  const htmlStyle = getComputedStyle(document.documentElement);
  const bodyStyle = getComputedStyle(document.body);
  const svgs = [...document.querySelectorAll('svg')].map(s => ({
    id: s.id || null,
    viewBox: s.getAttribute('viewBox') || null,
    selector: s.id ? '#' + s.id : 'svg'
  }));
  const targets = arg.targets.map(sel => ({
    selector: sel,
    elements: [...document.querySelectorAll(sel)].filter(isVisible).map(el => {
      const st = getComputedStyle(el);
      return {
        rect: rectOf(el),
        zIndex: st.zIndex,
        usesTopEnv: uses(el, 'top', 'env(safe-area-inset-top'),
        usesBottomEnv: uses(el, 'bottom', 'env(safe-area-inset-bottom')
      };
    })
  }));
  return {
    title: document.title,
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    meta: meta ? meta.content : null,
    htmlOverflow: [htmlStyle.overflowX, htmlStyle.overflowY],
    bodyOverflow: [bodyStyle.overflowX, bodyStyle.overflowY],
    htmlTouch: htmlStyle.touchAction,
    bodyTouch: bodyStyle.touchAction,
    scroll: {
      w: document.documentElement.scrollWidth,
      h: document.documentElement.scrollHeight,
      bodyW: document.body.scrollWidth,
      bodyH: document.body.scrollHeight
    },
    bg: bg ? {
      rect: rectOf(bg),
      position: bgStyle.position,
      zIndex: bgStyle.zIndex,
      backgroundImage: bgStyle.backgroundImage,
      backgroundColor: bgStyle.backgroundColor
    } : null,
    exit: exit ? {
      rect: rectOf(exit),
      position: exitStyle.position,
      zIndex: exitStyle.zIndex,
      touchAction: exitStyle.touchAction,
      topVals: propValues(exit, 'top'),
      leftVals: propValues(exit, 'left'),
      topmost: exitTopmost,
      hit: exitHit
    } : null,
    svgs,
    targets
  };
}
"""


def get_contract(page: Any, spec: Any) -> dict[str, Any]:
    return page.evaluate(
        CONTRACT_JS,
        {"exit": getattr(spec, "EXIT_SELECTOR", "#exitBtn"), "targets": list(spec.TARGETS)},
    )


def _overflow_locked(values: list[str]) -> bool:
    return all(v in ("hidden", "clip") for v in values)


def _overlaps(a: dict[str, Any], b: dict[str, Any], tolerance: float = 1.0) -> bool:
    return (
        a["left"] < b["right"] - tolerance
        and b["left"] < a["right"] - tolerance
        and a["top"] < b["bottom"] - tolerance
        and b["top"] < a["bottom"] - tolerance
    )


def _parse_z(value: str | None) -> int | None:
    if value is None or value == "auto":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def check_contract(s: Session, data: dict[str, Any], spec: Any, viewport: dict[str, Any], primary: bool) -> None:
    vw, vh = viewport["width"], viewport["height"]
    title = getattr(spec, "TITLE", None)
    if title:
        s.expect_eq(data["title"].strip(), title, "page title")

    if primary:
        meta = data.get("meta") or ""
        s.check("viewport-fit=cover" in meta, f"viewport meta must include viewport-fit=cover (got {meta!r})")
        s.check(
            re.search(r"user-scalable\s*=\s*no", meta) is not None
            or re.search(r"maximum-scale\s*=\s*1(?:\.0)?\b", meta) is not None,
            f"viewport meta must prevent zoom (user-scalable=no / maximum-scale=1), got {meta!r}",
        )
        s.check(
            _overflow_locked(data["htmlOverflow"]) or _overflow_locked(data["bodyOverflow"]),
            f"html/body must disable scrolling with overflow hidden/clip (html={data['htmlOverflow']}, body={data['bodyOverflow']})",
        )
        s.check(
            data["htmlTouch"] == "none" or data["bodyTouch"] == "none",
            f"touch-action: none is required on html/body (html={data['htmlTouch']!r}, body={data['bodyTouch']!r})",
        )

    # No scroll overflow at any viewport size.
    s.check(
        data["scroll"]["w"] <= vw + 1 and data["scroll"]["h"] <= vh + 1,
        f"page overflows viewport {vw}x{vh}: scroll {data['scroll']['w']}x{data['scroll']['h']}",
    )
    s.check(
        data["scroll"]["bodyW"] <= vw + 1 and data["scroll"]["bodyH"] <= vh + 1,
        f"body overflows viewport {vw}x{vh}: scroll {data['scroll']['bodyW']}x{data['scroll']['bodyH']}",
    )

    # Fixed full-screen #bg layer paints behind iOS safe areas.
    bg = data["bg"]
    s.check(bg is not None, "#bg full-screen backdrop layer is missing")
    s.check(bg["position"] == "fixed", f"#bg must be position: fixed (got {bg['position']!r})")
    r = bg["rect"]
    s.check(
        r["left"] <= 0.5 and r["top"] <= 0.5 and r["right"] >= vw - 0.5 and r["bottom"] >= vh - 0.5,
        f"#bg must cover the whole viewport {vw}x{vh}, got {r}",
    )
    s.expect_eq(bg["zIndex"], "0", "#bg z-index must be 0")
    has_paint = (bg["backgroundImage"] not in (None, "", "none")) or (
        bg["backgroundColor"] not in (None, "", "transparent", "rgba(0, 0, 0, 0)")
    )
    s.check(has_paint, "#bg must paint a visible background color or gradient")

    # Portrait-first scene viewBox.
    expected_vb = getattr(spec, "SCENE_VIEWBOX", None)
    if expected_vb:
        wanted = " ".join(str(expected_vb).split())
        found = any(" ".join((sv["viewBox"] or "").split()) == wanted for sv in data["svgs"])
        s.check(found, f'no SVG scene uses the declared portrait viewBox="{wanted}"')
    else:
        portrait = False
        for sv in data["svgs"]:
            parts = (sv["viewBox"] or "").replace(",", " ").split()
            if len(parts) == 4:
                try:
                    if float(parts[3]) > float(parts[2]) * 1.25:
                        portrait = True
                        break
                except ValueError:
                    pass
        s.check(portrait, "no portrait-first SVG viewBox found (declare SCENE_VIEWBOX in the QA spec)")

    # Hold-to-exit button.
    exit_sel = getattr(spec, "EXIT_SELECTOR", "#exitBtn")
    ex = data["exit"]
    s.check(ex is not None, f"exit button ({exit_sel}) is missing")
    er = ex["rect"]
    s.check(er["width"] >= 44 and er["height"] >= 44, f"exit button must be at least 44x44 CSS px (got {er['width']:.0f}x{er['height']:.0f})")
    s.expect_eq(ex["position"], "fixed", "exit button position")
    ez = _parse_z(ex["zIndex"])
    s.check(ez is not None and ez >= 50, f"exit button needs a high z-index above game content (got {ex['zIndex']!r})")
    if primary:
        s.check(
            any("env(safe-area-inset-top" in v and "14px" in v for v in ex["topVals"]),
            f"exit button top must use calc(env(safe-area-inset-top, 0px) + 14px), got {ex['topVals']}",
        )
        s.check(
            any("env(safe-area-inset-left" in v and "14px" in v for v in ex["leftVals"]),
            f"exit button left must use calc(env(safe-area-inset-left, 0px) + 14px), got {ex['leftVals']}",
        )
        s.check(abs(er["top"] - 14) <= 1.5 and abs(er["left"] - 14) <= 1.5, f"exit button should sit 14px from top/left when insets are 0 (got {er['top']:.1f}, {er['left']:.1f})")
    s.check(ex["topmost"], f"exit button is covered at its center by {ex['hit']!r} instead of being tappable")

    # Interactive game targets.
    min_px = getattr(spec, "MIN_TARGET_PX", 44)
    flat: list[tuple[str, dict[str, Any]]] = []
    max_target_z = -1
    for group in data["targets"]:
        sel = group["selector"]
        els = group["elements"]
        s.check(len(els) > 0, f"no visible interactive elements found for TARGETS selector {sel!r}")
        for idx, target in enumerate(els):
            label = f"{sel}[{idx}]"
            flat.append((label, target))
            r = target["rect"]
            s.check(
                r["left"] >= -1 and r["top"] >= -1 and r["right"] <= vw + 1 and r["bottom"] <= vh + 1,
                f"{label} extends outside viewport {vw}x{vh}: {r}",
            )
            s.check(
                r["width"] >= min_px and r["height"] >= min_px,
                f"{label} tap target is smaller than {min_px}px: {r['width']:.0f}x{r['height']:.0f}",
            )
            z = _parse_z(target.get("zIndex"))
            if z is not None:
                max_target_z = max(max_target_z, z)
            if viewport.get("strict_safe"):
                safe_top = viewport.get("safe_top", 0)
                safe_bottom = viewport.get("safe_bottom", 0)
                if not target["usesTopEnv"]:
                    s.check(
                        r["top"] >= safe_top,
                        f"{label} enters the top safe area: top={r['top']:.1f} < {safe_top} (and its CSS does not use env(safe-area-inset-top))",
                    )
                if not target["usesBottomEnv"]:
                    s.check(
                        r["bottom"] <= vh - safe_bottom,
                        f"{label} enters the bottom home-indicator safe area: bottom={r['bottom']:.1f} > {vh - safe_bottom} (and its CSS does not use env(safe-area-inset-bottom))",
                    )
    s.check(ez is not None and ez > max_target_z, f"exit button z-index {ex['zIndex']!r} is not above target z-index {max_target_z}")

    if viewport.get("strict_overlap", True):
        for i in range(len(flat)):
            for j in range(i + 1, len(flat)):
                if _overlaps(flat[i][1]["rect"], flat[j][1]["rect"]):
                    raise QAError(f"tap targets overlap: {flat[i][0]} and {flat[j][0]}")
    for label, target in flat:
        if _overlaps(target["rect"], er):
            raise QAError(f"tap target {label} overlaps the exit button")


def run_static_checks(spec: Any) -> int:
    from qa_core import Checker

    c = Checker()
    game_path = GAMES_DIR / str(spec.GAME)
    c.check(game_path.exists(), f"games/{spec.GAME} does not exist")
    game_path.read_text(encoding="utf-8")

    index_path = ROOT / "index.html"
    readme_path = ROOT / "README.md"
    sw_path = ROOT / "sw.js"
    c.check(index_path.exists(), "index.html is missing")
    c.check(readme_path.exists(), "README.md is missing")
    c.check(sw_path.exists(), "sw.js is missing")

    index_html = index_path.read_text(encoding="utf-8")
    c.check(
        re.search(rf'href=["\'](?:\./)?games/{re.escape(spec.GAME)}["\']', index_html) is not None,
        f'index.html is missing an <a href="./games/{spec.GAME}"> card',
    )

    keyword = getattr(spec, "README_KEYWORD", None) or getattr(spec, "TITLE", None)
    if keyword:
        readme = readme_path.read_text(encoding="utf-8")
        c.check(str(keyword) in readme, f"README.md must mention the game ({keyword!r})")

    sw_text = sw_path.read_text(encoding="utf-8")
    m = re.search(r"const\s+CACHE_NAME\s*=\s*['\"]([^'\"]+)['\"]", sw_text)
    c.check(m is not None, "sw.js must declare const CACHE_NAME = '...'")
    m2 = re.search(r"const\s+ASSETS\s*=\s*\[(.*?)\];", sw_text, re.S)
    c.check(m2 is not None, "sw.js must declare const ASSETS = [...]")
    assets = re.findall(r"['\"]([^'\"]+)['\"]", m2.group(1))
    c.check(f"./games/{spec.GAME}" in assets, f"sw.js ASSETS must include './games/{spec.GAME}'")
    missing: list[str] = []
    for asset in assets:
        if asset in ("./", "."):
            continue
        rel = asset[2:] if asset.startswith("./") else asset
        if not (ROOT / rel).exists():
            missing.append(asset)
    c.check(not missing, f"sw.js ASSETS references missing files: {', '.join(missing)}")
    return c.passed


def run_layout_scenario(
    browser: Any,
    base_url: str,
    spec: Any,
    opts: RunOptions,
    viewport: dict[str, Any],
) -> None:
    primary = viewport is PRIMARY_VIEWPORT
    with Scenario(
        browser,
        base_url,
        spec,
        opts,
        name=f"layout_{viewport['name']}",
        viewport=viewport,
        mobile=True,
        touch=True,
        dpr=2,
    ) as sc:
        page = sc.page
        page.goto(sc.game_url, wait_until="load")
        page.wait_for_timeout(350)
        data = get_contract(page, spec)
        check_contract(sc.s, data, spec, viewport, primary=primary)
        if opts.screenshots and primary:
            sc.s.screenshot("layout_primary")
        sc.check_clean()
