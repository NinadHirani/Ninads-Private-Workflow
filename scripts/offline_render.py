"""Render a local MP4 to a silent 9:16 review clip with timed captions and masks.

This mode has no network providers, uploads, or automatic publishing.
Mask coordinates refer to the final 1080x1920 portrait frame, not the source.
"""
import argparse
import json
import math
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

WIDTH, HEIGHT = 1080, 1920


def render(source, output, *, duration, captions=(), masks=()):
    source, output = Path(source).absolute(), Path(output).absolute()
    if source.is_symlink() or source.suffix.lower() != ".mp4" or not source.is_file():
        raise ValueError("Select a regular local MP4")
    if output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise ValueError("Select an unused MP4 path in an existing directory")
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 60:
        raise ValueError("Duration must be in (0, 60] seconds")
    if len(captions) > 30 or len(masks) > 20:
        raise ValueError("Too many captions or masks")
    filters = ["scale=1080:1920:force_original_aspect_ratio=increase",
               "crop=1080:1920", "setsar=1", "fps=30"]
    for box in masks:
        if len(box) != 4 or any(type(n) is not int for n in box):
            raise ValueError("Mask must be four integer pixel values")
        x, y, w, h = box
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > WIDTH or y+h > HEIGHT:
            raise ValueError("Mask must be within the final frame")
        filters.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill")
    with TemporaryDirectory(dir=output.parent, prefix=".render-") as tmp:
        root = Path(tmp)
        last_end = 0
        for index, item in enumerate(captions):
            start, end, text = item["start"], item["end"], item["text"]
            if any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end)) or not last_end <= start < end <= duration:
                raise ValueError("Captions must be ordered, non-overlapping and within duration")
            if not isinstance(text, str) or not text.strip() or len(text) > 100 or any(len(line) > 40 for line in text.splitlines()) or len(text.splitlines()) > 3:
                raise ValueError("Use up to three caption lines of at most 40 characters each")
            last_end = end
            (root / f"cap{index}.txt").write_text(text, encoding="utf-8")
            # A fixed caption strip is independent of the host's fallback font metrics.
            enabled = f"enable='gte(t,{start})*lt(t,{end})'"
            filters.append(f"drawbox=x=0:y=1510:w=1080:h=200:color=black@0.8:t=fill:{enabled}")
            filters.append(f"drawtext=textfile=cap{index}.txt:expansion=none:fontcolor=white:fontsize=40:"
                           f"x=(w-tw)/2:y=1536:{enabled}")
        staged = root / "render.mp4"
        args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin",
                "-protocol_whitelist", "file", "-f", "mov", "-i", str(source),
                "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1", "-an",
                "-t", str(duration), "-vf", ",".join(filters), "-c:v", "libx264",
                "-preset", "fast", "-threads", "2", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(staged)]
        subprocess.run(args, cwd=root, check=True, timeout=180, capture_output=True)
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                           "-show_format", "-of", "json", str(staged)], timeout=20))
        streams = info["streams"]
        if len(streams) != 1 or (streams[0]["width"], streams[0]["height"]) != (WIDTH, HEIGHT):
            raise ValueError("Unexpected output geometry or audio")
        actual = float(info["format"]["duration"])
        if abs(actual-duration) > 0.08:
            raise ValueError("Source is shorter than the requested duration")
        staged.chmod(0o600)
        os.link(staged, output)  # atomic publication; will never overwrite
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("output")
    p.add_argument("--spec", required=True, help="JSON with duration, captions and masks")
    args = p.parse_args()
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    print(render(args.source, args.output, **spec))
