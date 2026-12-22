import unittest

import support
from languages import LANGUAGES, detect
from speech_text import chunks


class LanguageTests(unittest.TestCase):
    def test_every_language_is_recognized(self):
        wrong = {c: detect(l.starter, list(LANGUAGES)) for c, l in LANGUAGES.items()
                 if detect(l.starter, list(LANGUAGES)) != c}
        self.assertEqual(wrong, {})

    def test_detects(self):
        both = ["en", "pl"]
        self.assertEqual(detect("Wszystko gotowe, możesz teraz sprawdzić.", both), "pl")
        self.assertEqual(detect("To jest dobry plan", both), "pl")
        self.assertEqual(detect("Everything is ready and you can test it.", both), "en")

    def test_only_chosen_languages(self):
        self.assertEqual(detect("Wszystko gotowe, możesz teraz sprawdzić.", ["en"]), "en")
        self.assertEqual(detect("Привіт усім", ["en", "pl"], "pl"), "pl")

    def test_unclear_uses_default(self):
        self.assertEqual(detect("OK 123", ["en", "pl"], "pl"), "pl")

    def test_short_title_follows_the_reply(self):
        polish = "# Plan podróży\n\nTo jest dobry plan na jutro.\n\n## Test\n\nJutro możesz tam być."
        self.assertEqual({l for l, _ in chunks(polish, ["en", "pl"])}, {"pl"})
        self.assertEqual({l for l, _ in chunks("# Plan\n\nThis is the plan for you.", ["en", "pl"])}, {"en"})

    def test_mixed_reply(self):
        self.assertEqual([l for l, _ in chunks("This is the first part of it.\n\nA to jest druga część tekstu.",
                                               ["en", "pl"])], ["en", "pl"])


if __name__ == "__main__":
    unittest.main()
