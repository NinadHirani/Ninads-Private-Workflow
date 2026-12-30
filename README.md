# AI Shorts Factory

A Python and FFmpeg workflow for preparing portrait video drafts for manual review.
The supported, local-first path below uses footage you own or have permission
to use. No accounts, provider calls, subscriptions or background posting are
needed. The legacy AI, scheduler, n8n and mobile dashboard are preserved for
development, but their live integrations are **not certified**. Automatic
YouTube/Instagram publishing is disabled; mock uploads are simulations only.

## Quick start (Linux/macOS)

Install Python 3.11+ and FFmpeg with FFprobe, libx264 and drawtext support.
The offline rendering and review commands need only Python's standard library.

1. Choose an existing local MP4 you own. Create a private directory (mode 0700).
2. Save this example as `render.json`. The source must be at least two seconds.
   Caption times are seconds; masks are opaque rectangles in **final** portrait
   coordinates, not source coordinates. Adjust them after examining the crop.

```json
{"duration":2,"captions":[{"start":0.5,"end":1.5,"text":"My original clip"}],"masks":[[0,0,200,200]]}
```

```bash
python scripts/offline_render.py owned.mp4 private/clip.mp4 --spec render.json
```

The render is silent by design, center cropped to 1080×1920, 30 fps, with
metadata stripped. Inspect the entire clip: masks are static and not automatic
face detection. Verify rights, the privacy mask, caption timing, and intended
destination. A clean output is published atomically, never overwritten.
A source shorter than the requested duration is rejected.

## Manual publishing handover

Write the social caption to `private/caption.txt`. After reviewing the **exact**
video, caption and destination, calculate three approval digests locally:

```bash
python -c 'from scripts.review_export import file_digest,text_digest; from pathlib import Path; print(file_digest("private/clip.mp4")); print(file_digest("private/caption.txt")); print(text_digest("instagram:your_account"))'
```

```bash
python scripts/review_export.py private/clip.mp4 private/review \
  --destination instagram:your_account --caption-file private/caption.txt \
  --expected-video-sha256 VIDEO_HASH --expected-caption-sha256 CAPTION_HASH \
  --expected-destination-sha256 DESTINATION_HASH --reviewed
```

Replace the three placeholders with the hashes printed above. The destination
can be `instagram:ACCOUNT` or `youtube:ACCOUNT`. Changing the video, caption
or destination invalidates approval. A repeated identical request returns the
same packet; a changed or tampered packet will not be overwritten. Interruptions
during staging cannot expose an incomplete packet. Review packets contain local
media and must not be committed or shared automatically.

The existing dual-upload queue is a **manual-only** status record; no consumer
automatically retries or posts. Do not run the legacy uploader or supply real
social credentials to test this project.

## Verification

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests/ -q
```

The focused offline tests generate three original synthetic color clips, verify
portrait geometry and decoded frame caption/mask timing, check hash binding and
manual export recovery. They require FFmpeg. Other tests exercise the legacy
pipeline with fixtures and mock providers. A passing test suite is not
verification of live accounts, content licensing or production hosting.

[Historical workflow documentation](docs/legacy-workflow.md) is retained for
reference only. Its automatic publishing instructions are obsolete.
