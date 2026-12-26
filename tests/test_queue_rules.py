import unittest

import support
from queue_rules import FINAL, MANUAL, NOTE, PROGRESS, Item, OpenChat, arrange


def item(chat, kind=FINAL, app="claude_code"):
    return Item(f"{chat} {kind}", app, chat, kind)


A, B, C = item("a"), item("b"), item("c")
A2, AP, BP, BP2 = item("a"), item("a", PROGRESS), item("b", PROGRESS), item("b", PROGRESS)


class RuleTests(unittest.TestCase):
    def test_queue(self):
        self.assertEqual(arrange("queue", A, [B], C), ([B, C], False))

    def test_newest_cuts_other_chats(self):
        self.assertEqual(arrange("newest", A, [B], C), ([C], True))

    def test_newest_keeps_one_chat_in_order(self):
        self.assertEqual(arrange("newest", AP, [], A2), ([A2], False))

    def test_latest_finishes_current(self):
        self.assertEqual(arrange("latest", A, [B], C), ([C], False))

    def test_progress_never_replaces_final(self):
        for rule in ("newest", "latest"):
            self.assertEqual(arrange(rule, A, [], BP), ([BP], False))
            for kind in (PROGRESS, NOTE):
                self.assertEqual(arrange(rule, None, [A, BP], item("c", kind))[0][0], A)
                self.assertFalse(arrange(rule, A, [], item("c", kind))[1])
        self.assertEqual(arrange("newest", AP, [], BP), ([BP], True))
        self.assertEqual(arrange("newest", AP, [BP], BP2), ([BP, BP2], True))

    def test_open_chat_only(self):
        self.assertEqual(arrange("open", None, [], B, lambda i: False), ([], False))
        self.assertEqual(arrange("open", A, [], B, lambda i: True), ([B], False))

    def test_asked_for_goes_first(self):
        manual = item("", MANUAL, "")
        self.assertEqual(arrange("open", A, [B], manual, lambda i: False), ([manual, B], True))

    def test_open_chat(self):
        chats = OpenChat()
        desktop = item("page", app="claude_chat")
        self.assertFalse(chats.includes(A))
        chats.wrote("claude_code", "a")
        self.assertTrue(chats.includes(A))
        self.assertFalse(chats.includes(B))
        self.assertFalse(chats.includes(desktop))
        chats.see("claude_chat", "page")
        self.assertTrue(chats.includes(desktop))
        chats.see("claude_chat", None)
        self.assertFalse(chats.includes(desktop))


if __name__ == "__main__":
    unittest.main()
