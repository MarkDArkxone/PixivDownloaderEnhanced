"""Offline regression checks: no Pixiv account, cookies, or network."""
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import requests

from pixiv_downloader_gui import PixivDownloaderApp, image_extension, safe_name


class ReleaseTests(unittest.TestCase):
    URL = "https://i.pximg.net/sample.JPG?x=1"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "work.jpg"
        self.response = requests.Response()
        self.response.status_code = 200
        self.response.headers["Content-Type"] = "image/jpeg"
        self.response._content = b"local fixture"
        self.response._content_consumed = True
        self.app = SimpleNamespace(stop_event=threading.Event(), GET=Mock(return_value=self.response))
        self.addCleanup(self.response.close)

    def download(self, url=None):
        return PixivDownloaderApp.download_file(self.app, None, url or self.URL, self.path)

    def test_safe_filename(self):
        self.assertEqual(safe_name("  a/b\t<>  . "), "a_b___")
        self.assertEqual(safe_name("a   b"), "a b")
        self.assertEqual(len(safe_name("z" * 200)), 120)

    def test_expected_image(self):
        self.assertEqual(image_extension(self.URL), ".jpg")

    def test_rejects_other_hosts_and_non_https(self):
        for url in ("https://example.invalid/a.jpg", "http://i.pximg.net/a.jpg",
                    "https://i.pximg.net@example.invalid/a.jpg", "https://i.pximg.net/a.html"):
            with self.subTest(url=url):
                self.assertFalse(self.download(url))
        self.app.GET.assert_not_called()

    def test_atomic_success(self):
        self.assertTrue(self.download())
        self.assertEqual(self.path.read_bytes(), b"local fixture")
        self.assertFalse(self.app.GET.call_args.kwargs["allow_redirects"])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_rejects_redirect(self):
        self.response.status_code = 302
        self.assertFalse(self.download())
        self.assertFalse(self.path.exists())

    def test_rejects_nonimage(self):
        self.response.headers["Content-Type"] = "text/html"
        self.assertFalse(self.download())
        self.assertFalse(self.path.exists())

    def test_rejects_empty_body(self):
        self.response._content = b""
        self.assertFalse(self.download())
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_preserves_file_on_stream_error(self):
        self.path.write_bytes(b"existing")
        def chunks(**_):
            yield b"partial"
            raise requests.ConnectionError()
        self.response.iter_content = chunks
        self.assertFalse(self.download())
        self.assertEqual(self.path.read_bytes(), b"existing")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_cancel_during_download(self):
        def chunks(**_):
            yield b"partial"
            self.app.stop_event.set()
            yield b"next"
        self.response.iter_content = chunks
        self.assertFalse(self.download())
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_cancel_before_download_has_no_network(self):
        self.app.stop_event.set()
        self.assertFalse(self.download())
        self.app.GET.assert_not_called()
