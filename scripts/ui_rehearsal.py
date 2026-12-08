"""Rehearse the whole web demo against a locally served chain (scripts/local_rpc.py).

Clicks every step in order, waits for each transaction, captures screenshots and any
page error, and prints the trace so JS bugs surface without spending testnet gas.
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.cache/ms-playwright")
os.environ.setdefault("TMPDIR", "/workspace/.tmp")

from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "rehearsal"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8546/"
STEPS = ["invoice", "pay", "quote", "inject", "cap", "approval", "approve", "settle", "refund", "revoke"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    errors, cons = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: cons.append(f"{m.type}: {m.text}") if m.type == "error" else None)
        pg.goto(URL, wait_until="load")
        pg.wait_for_timeout(3500)
        pg.screenshot(path=str(OUT / "00-home.png"), full_page=True)
        for i, s in enumerate(STEPS, 1):
            btn = pg.locator(f"#step-{s} .run")
            btn.scroll_into_view_if_needed()
            btn.click()
            # wait until the row leaves the "running" state
            for _ in range(60):
                pg.wait_for_timeout(500)
                cls = pg.get_attribute(f"#step-{s}", "class")
                if "running" not in cls:
                    break
            pg.wait_for_timeout(800)
            pg.screenshot(path=str(OUT / f"{i:02d}-{s}.png"), full_page=True)
            out = pg.inner_text(f"#step-{s} .out")
            print(f"{i:02d} {s:8s} -> {out.strip()[:150]}")
        pg.screenshot(path=str(OUT / "99-final.png"), full_page=True)
        if "--reset" in sys.argv:
            pg.eval_on_selector("#restoreBtn", "el => { el.hidden = false; el.disabled = false; }")
            pg.click("#restoreBtn")
            pg.wait_for_timeout(25000)
            pg.screenshot(path=str(OUT / "98-after-reset.png"), full_page=True)
            for s2 in ("invoice", "pay", "quote"):
                pg.locator(f"#step-{s2} .run").click()
                for _ in range(60):
                    pg.wait_for_timeout(500)
                    if "running" not in pg.get_attribute(f"#step-{s2}", "class"):
                        break
                print(f"after-reset {s2}: " + pg.inner_text(f"#step-{s2} .out").strip()[:120])
            pg.screenshot(path=str(OUT / "97-second-run.png"), full_page=True)
        trace = pg.inner_text("#trace")
        (OUT / "trace.txt").write_text(trace)
        print("\n--- agent trace ---")
        print(trace[-1500:])
        b.close()

    if errors:
        print("\nPAGE ERRORS:")
        for e in errors:
            print("  ", e[:300])
    if cons:
        print("\nCONSOLE ERRORS:")
        for c in cons[:10]:
            print("  ", c[:300])
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
