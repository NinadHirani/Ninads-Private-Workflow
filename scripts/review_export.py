"""Local manual publishing handover. Does not connect to social platforms."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_VIDEO_BYTES = 1024 * 1024 * 1024


def live_upload_allowed():
    """Hold programmatic posting while verified platform integration is reviewed."""
    return False


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_review_export(video, output, *, destination, caption, reviewed=False, expected_video_sha256=None, expected_caption_sha256=None):
    if not reviewed:
        raise ValueError("Review the exact final video, privacy, rights, captions and account first.")
    video, output = Path(video), Path(output)
    if video.is_symlink() or not video.is_file() or video.suffix.lower() != ".mp4":
        raise ValueError("Select a regular final MP4 file")
    if not 0 < video.stat().st_size <= MAX_VIDEO_BYTES:
        raise ValueError("Invalid video size")
    if not destination or len(destination) > 120 or not destination.startswith(("instagram:", "youtube:")):
        raise ValueError("Specify the exact destination account")
    if not isinstance(caption, str) or len(caption) > 5000:
        raise ValueError("Invalid caption")
    if output.exists() or not output.parent.is_dir():
        raise ValueError("Use an unused folder within an existing private directory")
    expected = file_digest(video)
    caption_digest = hashlib.sha256(caption.encode()).hexdigest()
    if expected_video_sha256 != expected or expected_caption_sha256 != caption_digest:
        raise ValueError("Approved video or caption hash does not match; review again.")
    with TemporaryDirectory(dir=output.parent, prefix=".review-") as tmp:
        staged = Path(tmp) / "packet"
        staged.mkdir(mode=0o700)
        shutil.copyfile(video, staged / "video.mp4")
        if file_digest(staged / "video.mp4") != expected:
            raise ValueError("Video changed during review; review again.")
        (staged / "caption.txt").write_text(caption, encoding="utf-8")
        (staged / "review.json").write_text(json.dumps({
            "destination": destination, "sha256": expected,
            "caption_sha256": caption_digest,
            "status": "reviewed_manual_export_not_posted",
        }, indent=2), encoding="utf-8")
        for item in staged.iterdir():
            os.chmod(item, 0o600)
        # Never overwrite a prior packet.
        output.mkdir(mode=0o700, exist_ok=False)
        for item in staged.iterdir():
            item.rename(output / item.name)
    return expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("output")
    parser.add_argument("--destination", required=True)
    parser.add_argument("--caption-file", required=True)
    parser.add_argument("--reviewed", action="store_true")
    parser.add_argument("--expected-video-sha256", required=True)
    parser.add_argument("--expected-caption-sha256", required=True)
    args = parser.parse_args()
    prepare_review_export(args.video, args.output, destination=args.destination,
                          caption=Path(args.caption_file).read_text(encoding="utf-8"), reviewed=args.reviewed,
                          expected_video_sha256=args.expected_video_sha256,
                          expected_caption_sha256=args.expected_caption_sha256)
    print("Manual review packet created. Nothing posted.")
