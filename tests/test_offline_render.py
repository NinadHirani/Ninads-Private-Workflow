import json
import shutil
import subprocess
from pathlib import Path

import pytest
from scripts.offline_render import render
from scripts.review_export import file_digest, text_digest, prepare_review_export

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")


def _pixel(path, time, x, y):
    rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(time), "-i", str(path),
        "-vf", f"crop=2:2:{x}:{y},format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-"])
    return max(rgb)


@pytest.mark.parametrize("size", ["640x360", "360x640", "480x480"])
def test_offline_portrait_caption_mask_and_exact_packet(tmp_path, size):
    source=tmp_path/"original.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",f"color=c=red:s={size}:r=30",
        "-t","2","-c:v","libx264","-pix_fmt","yuv420p",str(source)],check=True)
    target=tmp_path/"clip.mp4"
    render(source,target,duration=2,captions=[dict(start=.5,end=1.5,text="Local test")], masks=[[0,0,200,200]])
    assert _pixel(target, .3, 50, 50) < 25
    assert _pixel(target, .3, 500, 500) > 180
    # Sample the strip away from glyphs; verify white caption glyphs separately.
    assert _pixel(target,.2,100,1540) > 180
    assert _pixel(target,1.0,100,1540) < 180
    assert _pixel(target,1.8,100,1540) > 180
    frame = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", "1", "-i", str(target),
        "-vf", "crop=900:160:90:1520,format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-"])
    assert sum(min(frame[i:i+3]) > 220 for i in range(0,len(frame),3)) > 100
    with pytest.raises(ValueError):
        render(source,target,duration=2)
    record=dict(destination="instagram:fixture",caption="Original synthetic clip",reviewed=True,
                expected_video_sha256=file_digest(target),
                expected_caption_sha256=text_digest("Original synthetic clip"),
                expected_destination_sha256=text_digest("instagram:fixture"))
    packet=tmp_path/"review"
    prepare_review_export(target,packet,**record)
    prepare_review_export(target,packet,**record)
    assert json.loads((packet/"review.json").read_text())["status"]=="reviewed_manual_export_not_posted"


def test_mock_scene_collection_never_calls_image_provider(tmp_path, monkeypatch):
    from scripts import scene_generator as scenes
    sample=tmp_path/"fixture.mp4"
    sample.write_bytes(b"fixture")
    monkeypatch.setenv("SHORTS_MOCK", "1")
    monkeypatch.setenv("SHORTS_SAMPLE_VIDEO",str(sample))
    monkeypatch.setattr(scenes, "download_pollinations_image",lambda *a: pytest.fail("provider called"))
    result=scenes.collect_scenes("original synthetic topic",3,str(tmp_path),n_scenes=2)
    assert len(result)==2 and sum(x["durationInFrames"] for x in result)==90
    assert all(x["src"]==str(sample) for x in result)
