import json
import hashlib
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from scripts.review_export import prepare_review_export, file_digest, live_upload_allowed

class ReviewTests(unittest.TestCase):
    def test_explicit_review_and_hash(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            video=root/"synthetic.mp4"
            video.write_bytes(b"fixture bytes (not a real media file)")
            output=root/"review"
            with self.assertRaises(ValueError):
                prepare_review_export(video, output, destination="instagram:fixture", caption="Example")
            approved={"expected_video_sha256":file_digest(video), "expected_caption_sha256":hashlib.sha256(b"Example").hexdigest(), "expected_destination_sha256":hashlib.sha256(b"instagram:fixture").hexdigest()}
            with self.assertRaises(ValueError):
                prepare_review_export(video, output, destination="instagram:fixture", caption="Changed", reviewed=True, **approved)
            with self.assertRaises(ValueError):
                prepare_review_export(video, output, destination="instagram:fixture", caption="Example", reviewed=True)
            expected=prepare_review_export(video, output, destination="instagram:fixture", caption="Example", reviewed=True, **approved)
            self.assertEqual(expected,file_digest(output/"video.mp4"))
            record=json.loads((output/"review.json").read_text())
            self.assertEqual(record["status"],"reviewed_manual_export_not_posted")
            self.assertEqual(record["destination"],"instagram:fixture")
            self.assertEqual(expected, prepare_review_export(video, output, destination="instagram:fixture", caption="Example", reviewed=True, **approved))
            with self.assertRaises(ValueError):
                prepare_review_export(video, root/"different", destination="youtube:other", caption="Example", reviewed=True, **approved)
            (output/"caption.txt").write_text("tampered")
            with self.assertRaises(ValueError):
                prepare_review_export(video, output, destination="instagram:fixture", caption="Example", reviewed=True, **approved)

    def test_interrupted_export_recovers(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            video=root/"sample.mp4"
            video.write_bytes(b"synthetic fixture")
            output=root/"review"
            approved=dict(destination="youtube:fixture", caption="Example", reviewed=True,
                          expected_video_sha256=file_digest(video),
                          expected_caption_sha256=hashlib.sha256(b"Example").hexdigest(),
                          expected_destination_sha256=hashlib.sha256(b"youtube:fixture").hexdigest())
            with patch("scripts.review_export.shutil.copyfile", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    prepare_review_export(video, output, **approved)
            self.assertFalse(output.exists())
            prepare_review_export(video, output, **approved)
            self.assertTrue((output/"review.json").is_file())

    def test_live_upload_is_held(self):
        self.assertFalse(live_upload_allowed())

    def test_live_adapters_hold_and_mocks_are_safe(self):
        from scripts import instagram_uploader as ig, uploader as yt
        with tempfile.TemporaryDirectory() as work:
            video=Path(work)/"sample.mp4"
            video.write_bytes(b"synthetic fixture")
            env={"SHORTS_MOCK":"0", "IG_USERNAME":"fixture_user", "IG_PASSWORD":"fixture_pass", "YOUTUBE_CLIENT_ID":"fixture_id", "YOUTUBE_CLIENT_SECRET":"fixture_secret", "YOUTUBE_REFRESH_TOKEN":"fixture_token"}
            with patch.dict("os.environ",env,clear=True), patch.object(ig,"_new_client",side_effect=AssertionError("live client")):
                self.assertIn("on hold",ig.upload_to_instagram(str(video))["error"])
                self.assertIn("on hold",yt.upload_to_youtube(str(video))["error"])
            with patch.dict("os.environ",{"SHORTS_MOCK":"1"},clear=True), patch.object(ig,"_new_client",side_effect=AssertionError("live client")):
                self.assertEqual(ig.upload_to_instagram(str(video))["mode"],"MOCK")
                self.assertEqual(yt.upload_to_youtube(str(video))["mode"],"MOCK")

if __name__ == "__main__":
    unittest.main()
