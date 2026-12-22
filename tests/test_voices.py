import tempfile
import unittest
from pathlib import Path

import numpy as np

import support
from voices import RATE, VoiceError, Voices, read_audio, trim, write_wav

SOUND = (np.sin(np.arange(RATE * 12) / 20) * 0.5).astype("float32")


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.settings = support.new_settings(languages=["en", "pl"])
        self.voices = Voices(self.settings, Path(tempfile.mkdtemp(dir=support.DATA.name)) / "voices")

    def add(self, name, language, **more):
        return self.voices.save(name, language, "Some words.", SOUND[:RATE * 5], **more)

    def test_first_voice_is_chosen_and_others_wait(self):
        a, b = self.add("A", "pl"), self.add("Żółty", "pl")
        self.assertEqual(self.voices.chosen("pl").id, a.id)
        self.assertEqual(self.voices.next("pl").id, b.id)
        self.assertEqual(self.voices.chosen("pl").id, b.id)
        self.assertEqual(self.voices.next("pl").id, a.id)

    def test_new_language_is_turned_on(self):
        self.add("A", "de")
        self.assertIn("de", self.settings["languages"])

    def test_other_language_and_stand_in(self):
        self.assertIsNone(self.voices.chosen("pl"))
        a = self.add("A", "en")
        self.assertEqual(self.voices.chosen("pl").id, a.id)

    def test_voice_per_app(self):
        a, b = self.add("A", "en"), self.add("B", "en")
        self.settings["app_voices"] = {"claude": {}, "chatgpt": {"en": b.id}}
        self.assertEqual(self.voices.chosen("en", "codex").id, a.id)
        self.settings["voice_per_app"] = True
        self.assertEqual(self.voices.chosen("en", "codex").id, b.id)
        self.assertEqual(self.voices.chosen("en", "claude_code").id, a.id)

    def test_missing_words_never_used_silently(self):
        a = self.add("A", "en")
        file = a.folder / "voice.json"
        file.write_text(file.read_text(encoding="utf-8").replace("Some words.", ""), encoding="utf-8")
        self.assertFalse(self.voices.get(a.id).ready)
        self.assertIsNone(self.voices.chosen("en"))

    def test_problems_are_explained(self):
        self.add("A", "en")
        for call in (lambda: self.add("a", "en"), lambda: self.add(" ", "en"),
                     lambda: self.voices.save("B", "en", " ", SOUND), lambda: self.voices.save("B", "en", "x")):
            with self.assertRaises(VoiceError):
                call()

    def test_edit_and_remove(self):
        a = self.add("A", "en")
        self.voices.save("New name", "en", "Other words.", voice_id=a.id)
        self.assertEqual((self.voices.get(a.id).name, self.voices.get(a.id).words), ("New name", "Other words."))
        self.voices.remove(a.id)
        self.voices.remove("..")
        self.assertEqual(self.voices.all(), [])
        self.assertTrue(self.voices.root.exists())

    def test_trim(self):
        self.assertEqual(len(trim(SOUND, 1, 6)), RATE * 5)
        for start, end in ((0, 2), (0, 11.5), (9, 12.9)):
            with self.subTest(start=start), self.assertRaises(VoiceError):
                trim(SOUND, start, end if end != 12.9 else 11)
        with self.assertRaises(VoiceError):
            trim(SOUND * 0, 0, 5)

    def test_reading_audio(self):
        path = self.settings.path.with_name("x.wav")
        write_wav(path, SOUND)
        self.assertLess(np.abs(read_audio(path) - SOUND).max(), 0.001)
        path.write_text("not audio")
        with self.assertLogs("voice"), self.assertRaises(VoiceError):
            read_audio(path)


if __name__ == "__main__":
    unittest.main()
