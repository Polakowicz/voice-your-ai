"""Runs the real update.ps1 against a stand-in for GitHub, with an installer that only notes how it was called."""
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import support
import updates

ROOT = support.APP.parent
INSTALLER = """param([string]$Folder, [switch]$Update, [switch]$Quiet)
Set-Content -LiteralPath (Join-Path $Folder "called.txt") -Value "$Update $Quiet"
exit 7
"""


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = self.server.files.get(self.path)
        self.send_response(200 if body is not None else 404)
        self.send_header("Content-Type", "application/json" if self.path == "/latest" else "application/octet-stream")
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")

    def log_message(self, *_):
        pass


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(dir=support.DATA.name)) / "Zażółć app"
        self.folder.mkdir()
        shutil.copy(ROOT / "update.ps1", self.folder)
        self.marker = self.folder / "voiceyourai.installed"
        self.marker.write_text("0.1.9\r\n")
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.release("0.1.10")

    def release(self, version, digest=None):
        packed, name = io.BytesIO(), f"VoiceYourAI-{version}.zip"
        with zipfile.ZipFile(packed, "w") as file:
            file.writestr(f"VoiceYourAI-{version}/install.ps1", INSTALLER)
        body, here = packed.getvalue(), f"http://127.0.0.1:{self.server.server_port}"
        self.server.files = {
            f"/{name}": body, f"/{name}.sha256": f"{digest or hashlib.sha256(body).hexdigest()}  {name}\n".encode(),
            "/latest": json.dumps({"tag_name": f"v{version}", "assets": [
                {"name": n, "browser_download_url": f"{here}/{n}"} for n in (name, f"{name}.sha256")]}).encode()}

    def update(self, **env):
        done = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                               str(self.folder / "update.ps1"), "-Quiet", "-Latest",
                               f"http://127.0.0.1:{self.server.server_port}/latest"],
                              capture_output=True, text=True, errors="replace", timeout=60, env={**os.environ, **env})
        called = self.folder / "called.txt"
        return done.returncode, " ".join(done.stdout.split()), called.read_text().strip() if called.exists() else None

    def test_newer_release_is_handed_to_its_installer(self):
        code, said, called = self.update()
        self.assertEqual((code, called), (7, "True True"), said)  # 7 is the stand-in installer's own result
        self.assertIn("Installed version: 0.1.9", said)

    def test_started_from_powershell_7(self):
        """PowerShell 7 passes on its own modules, which Windows PowerShell can't load."""
        module = self.folder.parent / "7" / "Microsoft.PowerShell.Utility"
        module.mkdir(parents=True)
        (module / "Microsoft.PowerShell.Utility.psd1").write_text(
            "@{ ModuleVersion = '7.0.0.0'; PowerShellVersion = '3.0'; CompatiblePSEditions = @('Core')\n"
            "GUID = '1DA87E53-152B-403E-98DC-74D7B4D63D59'; FunctionsToExport = @()\n"
            "CmdletsToExport = @('Get-FileHash', 'Write-Host', 'Invoke-RestMethod', 'Invoke-WebRequest') }")
        code, said, called = self.update(PSMODULEPATH=str(module.parent))
        self.assertEqual((code, called), (7, "True True"), said)

    def test_nothing_happens_without_a_newer_release(self):
        for version in ("0.1.9", "0.1.8"):
            self.release(version)
            code, said, called = self.update()
            self.assertEqual((code, called), (0, None), said)
            self.assertIn("already have the latest", said)

    def test_interrupted_update_can_be_repeated(self):
        self.marker.write_text("unfinished\r\n")
        self.release("0.1.9")
        self.assertEqual(self.update()[2], "True True")

    def test_damaged_download_is_not_used(self):
        self.release("0.2.0", digest="0" * 64)
        code, said, called = self.update()
        self.assertEqual((code, called), (1, None))
        self.assertIn("checksum was wrong", said)

    def test_problems_are_explained(self):
        self.server.files = {}
        code, said, called = self.update()
        self.assertEqual((code, called), (1, None))
        self.assertIn("GitHub couldn't be reached", said)
        (self.folder / ".git").mkdir()
        self.assertIn("copy of the source code", self.update()[1])

    def test_version_shown_in_the_app(self):
        with mock.patch.object(updates.paths, "HOME", self.folder):
            self.assertIsNone(updates.version())  # there is no update.cmd
            (self.folder / "update.cmd").touch()
            self.assertEqual(updates.version(), "0.1.9")
            self.marker.write_text("unfinished")
            self.assertEqual(updates.version(), "unfinished")
            (self.folder / ".git").mkdir()
            self.assertIsNone(updates.version())

    def test_installer_and_package_have_the_same_version(self):
        installer = re.search(r'\$Version = "(.+)"', (ROOT / "install.ps1").read_text(encoding="utf-8")).group(1)
        package = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
        self.assertEqual(installer, package)


if __name__ == "__main__":
    unittest.main()
