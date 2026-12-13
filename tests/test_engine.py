import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engine


class Response(io.BytesIO):
    def geturl(self):
        return "https://anoma.ly/tests/fixture"


class LockedDownload(unittest.TestCase):
    def test_lock_platforms(self):
        lock = json.loads((engine.ROOT / "engine.lock.json").read_text())
        self.assertEqual(set(lock["targets"]), {"macos-arm64", "windows-x64"})
        for asset in lock["targets"].values():
            self.assertTrue(engine.url_for(asset).startswith(engine.BASE))

    def test_download_integrity(self):
        data = b"synthetic archive"
        asset = dict(sha256=hashlib.sha256(data).hexdigest(), size=len(data), filename="test.zip")
        for index, body in enumerate([data, b"x" * len(data), data + b"x"]):
            with tempfile.TemporaryDirectory() as td, patch.object(
                engine.urllib.request, "urlopen", return_value=Response(body)
            ):
                dest = Path(td) / "incoming"
                if index == 0:
                    engine.download(asset, dest)
                    self.assertEqual(dest.read_bytes(), data)
                else:
                    with self.assertRaises(ValueError):
                        engine.download(asset, dest)

    def test_destination_not_overwritten(self):
        with tempfile.TemporaryDirectory() as td, patch.object(engine, "native_target", return_value="macos-arm64"):
            dest = Path(td) / "present"
            dest.mkdir()
            (dest / "sentinel").write_text("keep")
            with self.assertRaisesRegex(ValueError, "already exists"):
                engine.install({"targets": {"macos-arm64": {}}}, dest)
            self.assertEqual((dest / "sentinel").read_text(), "keep")
