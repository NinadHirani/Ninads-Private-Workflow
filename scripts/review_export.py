"""Create a private, idempotent manual publishing packet. Never posts."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_VIDEO_BYTES = 1024 * 1024 * 1024


def live_upload_allowed():
    """Hold programmatic posting while verified platform integration is reviewed."""
    return False


def text_digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _matches(output, record, caption):
    if output.is_symlink() or not output.is_dir():
        return False
    paths = [output / name for name in ("video.mp4", "caption.txt", "review.json")]
    if any(path.is_symlink() or not path.is_file() for path in paths):
        return False
    try:
        return (json.loads(paths[2].read_text(encoding="utf-8")) == record
                and file_digest(paths[0]) == record["sha256"]
                and paths[1].read_bytes() == caption.encode("utf-8"))
    except (OSError, ValueError, UnicodeError):
        return False


def prepare_review_export(video, output, *, destination, caption, reviewed=False,
                          expected_video_sha256=None, expected_caption_sha256=None,
                          expected_destination_sha256=None):
    if not reviewed:
        raise ValueError("Review the exact final video, privacy, rights, captions and account first.")
    video, output = Path(video), Path(output)
    if video.is_symlink() or not video.is_file() or video.suffix.lower() != ".mp4":
        raise ValueError("Select a regular final MP4 file")
    if not 0 < video.stat().st_size <= MAX_VIDEO_BYTES:
        raise ValueError("Invalid video size")
    if not isinstance(destination, str) or not re.fullmatch(r"(instagram|youtube):[A-Za-z0-9_@.\-]{1,100}", destination):
        raise ValueError("Specify the exact destination account")
    if not isinstance(caption, str) or len(caption) > 5000:
        raise ValueError("Invalid caption")
    if not output.parent.is_dir() or output.is_symlink():
        raise ValueError("Use a folder within an existing private directory")
    expected = file_digest(video)
    caption_digest = text_digest(caption)
    destination_digest = text_digest(destination)
    if (expected_video_sha256, expected_caption_sha256, expected_destination_sha256) != (
            expected, caption_digest, destination_digest):
        raise ValueError("Approved video, caption or destination does not match; review again.")
    record = {"destination": destination, "sha256": expected,
              "caption_sha256": caption_digest, "destination_sha256": destination_digest,
              "status": "reviewed_manual_export_not_posted"}
    # A persistent lock inode serializes cooperating exporters and is released on
    # process exit, including interruption. The containing directory must be private.
    lock_path = output.parent / (".review-lock-" + text_digest(output.name))
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if output.exists() or output.is_symlink():
            if _matches(output, record, caption):
                return expected
            raise ValueError("Existing packet differs; use another folder, never overwrite.")
        with TemporaryDirectory(dir=output.parent, prefix=".review-") as tmp:
            staged = Path(tmp) / "packet"
            staged.mkdir(mode=0o700)
            shutil.copyfile(video, staged / "video.mp4")
            if file_digest(staged / "video.mp4") != expected:
                raise ValueError("Video changed during review; review again.")
            (staged / "caption.txt").write_bytes(caption.encode("utf-8"))
            (staged / "review.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            for item in staged.iterdir():
                os.chmod(item, 0o600)
            # The completed directory becomes visible in one rename; a failed or
            # interrupted copy cannot leave a partially published packet.
            if output.exists() or output.is_symlink():
                raise ValueError("Destination appeared during export.")
            os.rename(staged, output)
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
    parser.add_argument("--expected-destination-sha256", required=True)
    args = parser.parse_args()
    prepare_review_export(args.video, args.output, destination=args.destination,
                          caption=Path(args.caption_file).read_bytes().decode("utf-8"),
                          reviewed=args.reviewed, expected_video_sha256=args.expected_video_sha256,
                          expected_caption_sha256=args.expected_caption_sha256,
                          expected_destination_sha256=args.expected_destination_sha256)
    print("Manual review packet ready. Nothing posted.")
