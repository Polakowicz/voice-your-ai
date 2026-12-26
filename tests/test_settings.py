import json
import unittest

import support
from settings import DEFAULTS, Settings


class SettingsTests(unittest.TestCase):
    def test_saves_and_reloads(self):
        s = support.new_settings(volume=0.5, code="read")
        s.put("voices", "pl", "deep-1")
        again = Settings(s.path)
        self.assertEqual((again["volume"], again["code"], again["voices"]), (0.5, "read", {"pl": "deep-1"}))
        self.assertFalse(again.is_new)

    def test_bad_values_refused(self):
        s = support.new_settings()
        for name, value in [("volume", 2), ("volume", True), ("code", "sing"), ("read_final", 1),
                            ("languages", []), ("languages", ["xx"]), ("nonsense", 1), ("voices", {"en": 3})]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                s[name] = value
        self.assertFalse(s.path.exists())

    def test_one_bad_value_does_not_lose_the_rest(self):
        s = support.new_settings(speed=1.2)
        data = json.loads(s.path.read_text())
        s.path.write_text(json.dumps({**data, "volume": "loud", "from_the_future": 1}))
        again = Settings(s.path)
        self.assertEqual((again["volume"], again["speed"]), (DEFAULTS["volume"], 1.2))

    def test_broken_file_is_kept_aside(self):
        s = support.new_settings(speed=1.2)
        s.path.write_text("{oops")
        with self.assertLogs("voice", "ERROR"):
            self.assertEqual(Settings(s.path)["speed"], 1.0)
        self.assertEqual(s.path.with_suffix(".broken.json").read_text(), "{oops")

    def test_new_shortcuts_reach_people_with_older_settings(self):
        s = support.new_settings()
        s.path.parent.mkdir(exist_ok=True)
        s.path.write_text(json.dumps({"hotkeys": {"mute": "", "stop": "ctrl+alt+q"}}))
        keys = Settings(s.path)["hotkeys"]
        self.assertEqual((keys["mute"], keys["stop"], keys["turn_off"]), ("", "ctrl+alt+q", "ctrl+shift+f6"))

    def test_changes_are_announced_once(self):
        s, seen = support.new_settings(), []
        s.watch(lambda name, value: seen.append((name, value)))
        s["speed"] = 1.1
        s["speed"] = 1.1
        self.assertEqual(seen, [("speed", 1.1)])

    def test_returned_values_are_copies(self):
        s = support.new_settings()
        s["apps"]["codex"] = False
        self.assertTrue(s["apps"]["codex"])


if __name__ == "__main__":
    unittest.main()
