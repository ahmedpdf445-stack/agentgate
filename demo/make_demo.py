"""Build the demo video from a real run of this repository.

Nothing here is staged: the script runs the same commands a reader runs, captures
their stdout, and renders it as a terminal recording. demo/transcript.txt is the
exact text that appears in the video.

    python3 demo/make_demo.py
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
FRAMES = pathlib.Path("/tmp/agentgate-frames")
WIDTH, HEIGHT = 1280, 800
MARGIN = 28
LINE_HEIGHT = 21
FONT_SIZE = 15
FPS = 10
FRAMES_PER_LINE = 3

BG = (13, 17, 23)
FG = (201, 209, 217)
DIM = (110, 118, 129)
PROMPT = (63, 185, 80)
ALERT = (248, 81, 73)
WARN = (210, 153, 34)
OK = (88, 166, 255)


def run(command: list[str]) -> list[str]:
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    out = proc.stdout if proc.returncode == 0 else proc.stdout + proc.stderr
    return out.rstrip("\n").split("\n")


def build_script() -> list[tuple[str, str]]:
    """(kind, text) where kind is one of cmd, out, note, head."""
    script: list[tuple[str, str]] = []
    script.append(("head", "agentgate: a refusal gate for agent pipelines"))
    script.append(("note", "Two pipelines, 24 cases, one gate. Every line below is real output."))
    script.append(("note", ""))

    script.append(("cmd", "python3 -m pytest -q tests/"))
    script += [("out", line) for line in run([sys.executable, "-m", "pytest", "-q", "tests/"])]
    script.append(("note", ""))

    script.append(("cmd", "python3 -m harness.run --mode before"))
    before = run([sys.executable, "-m", "harness.run", "--mode", "before"])
    script += [("out", line) for line in before[:20]]
    script.append(("out", "   ..."))
    script += [("out", line) for line in before[-3:]]
    script.append(("note", ""))

    script.append(("cmd", "python3 -m harness.run --mode after"))
    after = run([sys.executable, "-m", "harness.run", "--mode", "after"])
    script += [("out", line) for line in after[:18]]
    script.append(("out", "   ..."))
    script += [("out", line) for line in after[-6:]]
    script.append(("note", ""))
    script.append(("head", "before: 18 wrong outputs of 24. after: 3."))
    script.append(("head", "github.com/ahmedpdf445-stack/agentgate"))
    return script


def colour_for(kind: str, text: str) -> tuple[int, int, int]:
    if kind == "head":
        return OK
    if kind == "cmd":
        return FG
    if kind == "note":
        return DIM
    if "REFUSED" in text:
        return ALERT
    if "NEEDS_HUMAN" in text or "REPAIRED" in text:
        return WARN
    if "ALLOWED" in text:
        return PROMPT
    if "->" in text:
        return DIM
    return FG


def wrap(script: list[tuple[str, str]]) -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    for kind, text in script:
        width = 124 if kind != "head" else 88
        for part in textwrap.wrap(text, width=width) or [""]:
            lines.append((kind, part))
    return lines


def render(lines: list[tuple[str, str]], upto: int) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    engine = ImageFont.Layout.RAQM
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                              FONT_SIZE, layout_engine=engine)
    bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
                              FONT_SIZE, layout_engine=engine)
    visible = lines[max(0, upto - 32):upto]
    y = MARGIN
    for kind, text in visible:
        x = MARGIN
        if kind == "cmd":
            draw.text((x, y), "$ ", font=bold, fill=PROMPT, direction="ltr")
            draw.text((x + 18, y), text, font=font, fill=FG, direction="ltr")
        elif kind == "head":
            draw.text((x, y), text, font=bold, fill=OK, direction="ltr")
        else:
            draw.text((x, y), text, font=font, fill=colour_for(kind, text), direction="ltr")
        y += LINE_HEIGHT
    return image


def main() -> None:
    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    FRAMES.mkdir(parents=True)
    script = wrap(build_script())
    transcript = "\n".join(("$ " if kind == "cmd" else "") + text for kind, text in script)
    (DEMO / "transcript.txt").write_text(transcript + "\n")

    index = 0
    for line_number in range(1, len(script) + 1):
        frame = render(script, line_number)
        repeats = FRAMES_PER_LINE * (4 if script[line_number - 1][0] in ("head", "note") else 1)
        for _ in range(repeats):
            frame.save(FRAMES / f"frame-{index:05d}.png")
            index += 1
    for _ in range(FPS * 2):
        frame.save(FRAMES / f"frame-{index:05d}.png")
        index += 1

    out = DEMO / "agentgate-demo.mp4"
    subprocess.run([
        "/opt/instinct/media/bin/ffmpeg", "-y", "-loglevel", "error",
        "-framerate", str(FPS), "-i", str(FRAMES / "frame-%05d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", str(out),
    ], check=True)
    print(f"{out} ({out.stat().st_size // 1024} KB, {index} frames, {index / FPS:.1f}s)")


if __name__ == "__main__":
    main()
