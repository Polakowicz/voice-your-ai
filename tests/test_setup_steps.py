"""Setup steps with stand-in shortcut folders and Claude Code settings."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
import autostart
import setup_steps


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=support.DATA.name)) / "Zażółć 語"
        self.home.mkdir()
        self.claude = self.home / "claude"
        self.menu, self.startup = self.home / "menu.lnk", self.home / "startup.lnk"
        for patch in (mock.patch.dict("os.environ", CLAUDE_CONFIG_DIR=str(self.claude)),
                      mock.patch.object(setup_steps, "start_menu", lambda: self.menu),
                      mock.patch.object(autostart, "shortcut", lambda: self.startup)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_connect_and_remove(self):
        self.assertEqual(setup_steps.main("connected"), 4)
        self.claude.mkdir()
        self.assertEqual(setup_steps.main("connected"), 3)
        settings = self.claude / "settings.json"
        settings.write_text('{"model": "opus"}')
        setup_steps.main("connect")
        self.assertEqual(setup_steps.main("connected"), 0)
        self.assertEqual(setup_steps.main("remove"), 0)
        self.assertEqual(json.loads(settings.read_text()), {"model": "opus"})

    def test_broken_claude_settings_are_left_alone(self):
        self.claude.mkdir()
        (self.claude / "settings.json").write_text("{ broken")
        with mock.patch("builtins.print"):
            self.assertEqual((setup_steps.main("connect"), setup_steps.main("remove")), (1, 1))
        self.assertEqual((self.claude / "settings.json").read_text(), "{ broken")

    def test_removes_only_our_shortcuts(self):
        autostart.write_shortcut(self.menu)
        with mock.patch.object(autostart.paths, "APP", Path("C:/another copy/app")):
            autostart.write_shortcut(self.startup, "--hidden")
        setup_steps.main("remove")
        self.assertEqual((self.menu.exists(), self.startup.exists()), (False, True))

    def test_shortcut_in_a_folder_with_any_letters(self):
        with mock.patch.object(autostart.paths, "APP", self.home / "app"):
            autostart.write_shortcut(self.menu, "--hidden")
            self.assertTrue(autostart.target_is_here(self.menu))
        self.assertFalse(autostart.target_is_here(self.menu))


if __name__ == "__main__":
    unittest.main()
