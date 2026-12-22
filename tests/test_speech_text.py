import unittest

import support
from speech_text import chunks, clean, cost


def spoken(md, **options):
    return "\n".join(p for p, _ in clean(md, **options))


class CleanTests(unittest.TestCase):
    def test_code_blocks_removed(self):
        self.assertEqual(spoken("Before.\n\n```python\nprint('x')\n```\n\nAfter."), "Before.\nAfter.")
        self.assertEqual(spoken("Before.\n~~~\nsecret\n~~~\nAfter."), "Before.\nAfter.")

    def test_unclosed_code_block_removed(self):
        self.assertEqual(spoken("Before.\n```\nrm stuff"), "Before.")

    def test_table_removed(self):
        self.assertEqual(spoken("Intro.\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nEnd."), "Intro.\nEnd.")

    def test_links(self):
        self.assertEqual(spoken("See [the guide](https://a.b/c_(d)) now."), "See the guide now.")
        self.assertNotIn("http", spoken("Go to https://example.com/x?y=1 today."))
        self.assertIn("example.com", spoken("Go to https://example.com/x today.", links="read"))

    def test_paths_removed(self):
        text = r"Saved to C:\Users\me\file.txt and /usr/local/bin/x and src/app/main.ts:42 today."
        for bad in ("Users", "usr", "main", "42"):
            self.assertNotIn(bad, spoken(text))
        self.assertIn("main.ts", spoken(text, links="read"))

    def test_ordinary_slashes_kept(self):
        self.assertEqual(spoken("Use and/or here, 24/7."), "Use and/or here, 24/7.")

    def test_inline_code(self):
        self.assertEqual(spoken("Edit `config.json` first."), "Edit config.json first.")
        self.assertNotIn("{", spoken("Run `foo({a: 1})` first."))

    def test_markup_removed(self):
        self.assertEqual(spoken("## Title\n- **Bold** and *soft* item\n1. snake_case_name stays"),
                         "Title.\nBold and soft item.\nsnake_case_name stays.")

    def test_polish_kept(self):
        self.assertEqual(spoken("**Zażółć** gęślą jaźń."), "Zażółć gęślą jaźń.")

    def test_only_code_is_silent(self):
        self.assertEqual(chunks("```\nx = 1\n```"), [])
        self.assertEqual(chunks(""), [])


class OptionTests(unittest.TestCase):
    CODE = "Zrób to tak, bo to jest dobry sposób.\n\n```py\nx = 1\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |"

    def test_announce(self):
        texts = [t for _, t in chunks(self.CODE, ["en", "pl"], code="announce", tables="announce")]
        self.assertEqual(texts[1:], ["Blok kodu.", "Tabela."])

    def test_read(self):
        self.assertIn("x = 1.", spoken(self.CODE, code="read"))
        self.assertIn("a, b.\n1, 2.", spoken(self.CODE, tables="read"))

    def test_only_code_can_be_announced(self):
        self.assertEqual(chunks("```\nx\n```", code="announce"), [("en", "Code block.")])

    def test_first_paragraph(self):
        self.assertEqual([t for _, t in chunks("# Result\n\nFirst part here.\n\nSecond.", length="paragraph")],
                         ["Result.", "First part here."])

    def test_first_minute(self):
        text = "This is a sentence with several words in it. " * 100
        kept = sum(cost(t) for _, t in chunks(text, length="minute"))
        self.assertTrue(600 < kept <= 960, kept)
        self.assertEqual(chunks("Short.", length="minute"), chunks("Short."))


class ChunkTests(unittest.TestCase):
    def test_limits_and_nothing_lost(self):
        text = " ".join(f"Sentence number {i} has several words in it." for i in range(60))
        parts = [t for _, t in chunks(text)]
        self.assertLessEqual(len(parts[0]), 140)
        self.assertTrue(all(len(p) <= 280 for p in parts))
        self.assertEqual(" ".join(parts), text)

    def test_very_long_sentence(self):
        text = "word " * 300
        parts = [t for _, t in chunks(text)]
        self.assertTrue(all(len(p) <= 280 for p in parts))
        self.assertEqual(" ".join(parts).split(), (text.strip() + ".").split())

    def test_chinese_and_japanese(self):
        text = "这是第一句话，内容不多。" * 40
        parts = [t for _, t in chunks(text, ["en", "zh"])]
        self.assertTrue(all(cost(p) <= 280 for p in parts), [cost(p) for p in parts])
        self.assertEqual("".join(parts).replace(" ", ""), text)
        endless = "あ" * 500
        self.assertEqual("".join(t for _, t in chunks(endless, ["ja"])), endless + "。")

    def test_cyrillic_and_hindi_sentences(self):
        self.assertGreater(len(chunks("Это первое предложение текста. " * 20, ["ru"])), 2)
        self.assertGreater(len(chunks("यह एक वाक्य है। " * 30, ["hi"])), 1)


if __name__ == "__main__":
    unittest.main()
