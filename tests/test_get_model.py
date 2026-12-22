"""Downloads small files from a local server that can misbehave like a real network."""
import hashlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import support
import get_model

DATA = {"config.json": b"{}", "audio/model.bin": bytes(range(256)) * 20000}
FILES = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in DATA.items()}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        test, name = self.server.test, self.path[1:]
        test.asked.append((name, self.headers.get("Range")))
        trouble = test.trouble.pop(0) if test.trouble and name == "audio/model.bin" else None
        if trouble == "error":
            return self.send_error(503)
        data, start = DATA[name], 0
        if trouble == "damaged":
            data = b"x" * len(data)
        if self.headers.get("Range") and trouble != "ignore range":
            start = int(self.headers["Range"][6:-1])
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:start + 1_500_000] if trouble == "cut" else data[start:])

    def log_message(self, *args):
        pass


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.asked, self.trouble, self.said = [], [], []
        self.folder = Path(tempfile.mkdtemp(dir=support.DATA.name)) / "zażółć model"
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.test = self
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.source = f"http://127.0.0.1:{server.server_port}/"

    def run_it(self, *trouble):
        self.trouble = list(trouble)
        get_model.download(self.folder, self.source, FILES, self.said.append, lambda seconds: None)

    def assert_complete(self):
        self.assertEqual({n: (self.folder / n).read_bytes() for n in DATA}, DATA)
        self.assertEqual(list(self.folder.rglob("*.part")), [])

    def test_downloads_once(self):
        self.run_it()
        self.assert_complete()
        self.assertIn("100%", self.said[-1])
        self.asked.clear()
        self.run_it()
        self.assertEqual(self.asked, [])

    def test_continues_after_a_lost_connection(self):
        self.run_it("cut", "error", "cut")
        self.assert_complete()
        self.assertEqual([r for n, r in self.asked if n == "audio/model.bin"],
                         [None, "bytes=1500000-", "bytes=1500000-", "bytes=3000000-"])

    def test_server_that_starts_over(self):
        self.run_it("cut", "ignore range")
        self.assert_complete()

    def test_damaged_file_is_never_kept(self):
        self.run_it("damaged")
        self.assert_complete()
        (self.folder / "audio/model.bin").unlink()
        with self.assertRaisesRegex(get_model.DownloadError, "damaged"):
            self.run_it("damaged", "damaged")
        self.assertFalse((self.folder / "audio/model.bin").exists())

    def test_repairs_a_changed_file(self):
        self.run_it()
        (self.folder / "config.json").write_bytes(b"[]")
        self.run_it()
        self.assert_complete()

    def test_gives_up_with_advice_and_keeps_progress(self):
        with self.assertRaisesRegex(get_model.DownloadError, "Run the installer again"):
            self.run_it("cut", *["error"] * 6)
        self.assertEqual((self.folder / "audio/model.bin.part").stat().st_size, 1_500_000)


if __name__ == "__main__":
    unittest.main()
