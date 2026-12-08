"""Build the demo video from browser screenshots + captions with ffmpeg.

Usage: python3 scripts/build_video.py <slides.json>
slides.json: [{"img": "browser/shot1.png", "caption": "...", "dur": 7, "title": "optional"}]

Renders 1920x1080 segments (screenshot fitted, slow zoom, caption bar) and concatenates them.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "video"
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
FONT_B = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
W, H = 1920, 1080


def esc(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
            .replace("%", "\\%").replace(",", "\\,"))


def wrap(text: str, width: int = 96) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines[:2])


def segment(idx: int, slide: dict, workdir: Path) -> Path:
    img = Path(slide["img"])
    if not img.is_absolute():
        img = Path("/workspace") / img
    dur = slide.get("dur", 7)
    out = workdir / f"seg_{idx:02d}.mp4"

    fit = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
           f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x0a0c10,"
           f"zoompan=z='min(zoom+0.0003,1.04)':d={dur * 30}:s={W}x{H}:fps=30")
    filters = [
        fit,
        f"drawbox=x=0:y=0:w={W}:h=132:color=0x080a0e@0.99:t=fill",
        f"drawbox=x=0:y={H - 232}:w={W}:h=232:color=0x05070a@0.97:t=fill",
        f"drawbox=x=80:y={H - 232}:w=132:h=5:color=0xf5b544@1:t=fill",
    ]
    if slide.get("title"):
        filters.append(
            f"drawtext=fontfile={FONT_B}:text='{esc(slide['title'])}':"
            f"fontcolor=0xf5b544:fontsize=42:x=104:y=58"
        )
    if slide.get("caption"):
        cap = wrap(slide["caption"], 84)
        filters.append(
            f"drawtext=fontfile={FONT}:text='{esc(cap)}':fontcolor=0xe8edf4:fontsize=34:"
            f"line_spacing=14:x=104:y={H - 190}"
        )
    vf = ",".join(filters)
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", str(img), "-t", str(dur),
        "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
        "-preset", "medium", "-crf", "20", str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


def title_card(idx: int, slide: dict, workdir: Path) -> Path:
    dur = slide.get("dur", 5)
    out = workdir / f"seg_{idx:02d}.mp4"
    vf = (
        f"drawtext=fontfile={FONT_B}:text='{esc(slide['title'])}':fontcolor=0xf5b544:"
        f"fontsize=110:x=(w-text_w)/2:y=(h/2)-150,"
        f"drawtext=fontfile={FONT}:text='{esc(slide.get('caption', ''))}':fontcolor=0xcfd8e3:"
        f"fontsize=40:x=(w-text_w)/2:y=(h/2)+10"
    )
    cmd = [
        "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=0x0a0c10:s={W}x{H}:d={dur}:r=30",
        "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
        "-crf", "20", str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


def main():
    slides = json.loads(Path(sys.argv[1]).read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    segs = []
    for i, s in enumerate(slides):
        print(f"  segment {i}: {s.get('title') or s.get('img')}")
        segs.append(title_card(i, s, OUT) if s.get("card") else segment(i, s, OUT))
    listing = OUT / "concat.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in segs))
    final = OUT / "mandate-demo.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", "-movflags", "+faststart", str(final)],
        check=True, capture_output=True,
    )
    print("wrote", final)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
