"""Capture viewport-sized screenshots for the demo video.

Usage: python3 scripts/video_shots.py http://127.0.0.1:8546/ build/video_shots
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.cache/ms-playwright")
os.environ.setdefault("TMPDIR", "/workspace/.tmp")

from playwright.sync_api import sync_playwright  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8546/"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/workspace/work/qday/build/video_shots")


def shot(pg, name, scroll_to=None, wait=900):
    if scroll_to:
        pg.eval_on_selector(scroll_to, "el => el.scrollIntoView({block: 'center'})")
        pg.wait_for_timeout(wait)
    pg.screenshot(path=str(OUT / name))


def run_step(pg, step):
    pg.locator(f"#step-{step} .run").scroll_into_view_if_needed()
    pg.locator(f"#step-{step} .run").click()
    for _ in range(70):
        pg.wait_for_timeout(500)
        if "running" not in pg.get_attribute(f"#step-{step}", "class"):
            return
    raise RuntimeError(f"step {step} did not finish")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
        pg.goto(URL, wait_until="load")
        pg.wait_for_timeout(3500)
        shot(pg, "01-hero.png")
        pg.eval_on_selector(".heroCard", "el => el.scrollIntoView({block: 'center'})")
        pg.wait_for_timeout(600)
        shot(pg, "02-mandate.png")

        run_step(pg, "invoice")
        shot(pg, "03-invoice.png", "#step-invoice")
        run_step(pg, "pay")
        shot(pg, "04-paid.png", "#step-pay")
        run_step(pg, "quote")
        shot(pg, "05-quote.png", "#step-quote")
        run_step(pg, "inject")
        shot(pg, "06-blocked.png", "#step-inject")
        run_step(pg, "cap")
        shot(pg, "07-cap.png", "#step-cap")
        run_step(pg, "approval")
        shot(pg, "08-approval.png", "#step-approval")
        run_step(pg, "approve")
        run_step(pg, "settle")
        shot(pg, "09-approved.png", "#step-settle")
        shot(pg, "10-ledger.png", "#ledger")
        run_step(pg, "refund")
        run_step(pg, "revoke")
        shot(pg, "11-revoked.png", "#step-revoke")
        pg.evaluate("window.scrollTo(0,0)")
        pg.wait_for_timeout(600)
        shot(pg, "12-final.png")
        b.close()
    print("saved shots to", OUT)


if __name__ == "__main__":
    raise SystemExit(main())
