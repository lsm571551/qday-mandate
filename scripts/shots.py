"""Render the web app in headless Chromium, report console errors, save screenshots.

Usage:
  python3 scripts/shots.py file:///workspace/work/qday/web/index.html out.png [--click step-id ...]
"""
import sys
import os
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.cache/ms-playwright")
os.environ.setdefault("TMPDIR", "/workspace/.tmp")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    url = sys.argv[1]
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "build" / "shot.png"
    clicks = []
    args = sys.argv[3:]
    for i, a in enumerate(args):
        if a == "--click" and i + 1 < len(args):
            clicks.append(args[i + 1])

    mobile = "--mobile" in sys.argv
    vp = {"width": 390, "height": 844} if mobile else {"width": 1440, "height": 900}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=vp, device_scale_factor=2 if not mobile else 3,
                                is_mobile=mobile, has_touch=mobile)
        errors, logs = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: logs.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        page.goto(url, wait_until="load")
        page.wait_for_timeout(3000)
        for sel in clicks:
            try:
                page.click(sel, timeout=5000)
                page.wait_for_timeout(6000)
            except Exception as e:  # noqa: BLE001
                errors.append(f"click {sel}: {e}")
        out.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out), full_page=True)
        print("saved", out)
        if errors:
            print("\nPAGE ERRORS:")
            for e in errors:
                print("  ", e[:400])
        if logs:
            print("\nCONSOLE:")
            for l in logs[:20]:
                print("  ", l[:300])
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
