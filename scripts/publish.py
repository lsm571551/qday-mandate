"""Publish the finished demo: fill docs with live addresses, push main and gh-pages
(with the demo video), so the GitHub Pages site is the deployed app.

Usage: python3 scripts/publish.py [--video build/video/mandate-demo.mp4]
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEP = json.loads((ROOT / "build" / "deployment.json").read_text())
DEMO_URL = "https://lsm571551.github.io/qday-mandate/"
REPO = "https://github.com/lsm571551/qday-mandate.git"


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print("FAILED:", " ".join(map(str, cmd)))
        print(r.stdout[-800:], r.stderr[-800:])
        raise SystemExit(1)
    return r.stdout


# a fresh gh-pages clone has no author configured, so every commit names one
IDENTITY = ["-c", "user.name=Lee Sangmin", "-c", "user.email=lsm571551@gmail.com"]


def fill_docs(video_url: str):
    addr = DEP["mandate"]
    for name in ("README.md", "docs/SUBMISSION.md"):
        p = ROOT / name
        s = p.read_text()
        s = s.replace("{{MANDATE_ADDRESS}}", addr).replace("{{DEMO_URL}}", DEMO_URL)
        s = s.replace("{{VIDEO_URL}}", video_url)
        p.write_text(s)
    print("docs updated with", addr)


def main():
    video = None
    if "--video" in sys.argv:
        video = Path(sys.argv[sys.argv.index("--video") + 1]).resolve()
    video_url = f"{DEMO_URL}demo.mp4" if video else "(pending)"

    fill_docs(video_url)

    # main branch
    # main branch (skip the commit when the docs are already committed)
    run(["git", "add", "-A"], cwd=ROOT)
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                      capture_output=True, text=True).stdout.strip():
        run(["git", *IDENTITY, "-c", "commit.gpgsign=false", "commit", "-m",
             f"Live deployment: {DEP['mandate']} on QDay Aevum testnet"], cwd=ROOT)
        run(["git", "push", "origin", "main"], cwd=ROOT)
        print("main pushed")
    else:
        print("main already up to date")

    # gh-pages: fresh clone, replace contents with web/ (+ optional video)
    tmp = Path(tempfile.mkdtemp())
    clone = tmp / "site"
    run(["git", "clone", "--depth", "1", "--branch", "gh-pages", REPO, str(clone)])
    for child in clone.iterdir():
        if child.name == ".git":
            continue
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    for child in (ROOT / "web").iterdir():
        dest = clone / child.name
        if child.is_dir():
            shutil.copytree(child, dest)
        else:
            shutil.copy2(child, dest)
    if video:
        shutil.copy2(video, clone / "demo.mp4")
    run(["git", "add", "-A"], cwd=clone)
    run(["git", *IDENTITY, "-c", "commit.gpgsign=false", "commit", "-m", "Deploy the live demo"], cwd=clone)
    run(["git", "push", "origin", "gh-pages"], cwd=clone)
    print("gh-pages pushed →", DEMO_URL)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
