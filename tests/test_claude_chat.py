import unittest

import support
from sources.claude_chat import Turns, reply_markdown
from speech_text import clean

A, B, NEW = "https://claude.ai/chat/a", "https://claude.ai/chat/b", "https://claude.ai/new"


def run(steps):
    turns = Turns()
    return [turns.update(*s) for s in steps]


class TurnTests(unittest.TestCase):
    def test_speaks_once(self):
        self.assertEqual(run([(A, False), (A, True), (A, True), (A, False), (A, False), (A, False)]),
                         [False, False, False, False, True, False])

    def test_opening_and_switching_chats_is_silent(self):
        self.assertFalse(any(run([(A, False)] * 3 + [(B, False)] * 3)))

    def test_leaving_mid_reply_is_silent(self):
        self.assertFalse(any(run([(A, True), (B, False), (B, False), (B, False)])))
        self.assertFalse(any(run([(A, True), (None, False), (A, False), (A, False)])))

    def test_new_chat_gets_its_address_mid_reply(self):
        self.assertTrue(any(run([(NEW, True), (A, False), (A, False)])))

    def test_flicker_ignored(self):
        self.assertEqual(sum(run([(A, True), (A, False), (A, True), (A, False), (A, False)])), 1)


class Node:
    def __init__(self, kind, *children, name="", role="", classes=""):
        self.ControlTypeName, self.children, self.Name = kind + "Control", list(children), name
        self.role, self.ClassName = role, classes

    def GetPropertyValue(self, _):
        return self.role

    def GetChildren(self):
        return self.children


def text(value):
    return Node("Text", name=value, role="description")


def code(*lines):
    return Node("Text", *map(text, lines), role="code")


class ReplyTests(unittest.TestCase):
    def test_reply(self):
        reply = Node(
            "Group",
            Node("Text", text("Title"), name="Title", role="heading"),
            Node("Group", text("Edit "), code("config.json"), text(" and "),
                 Node("Text", text("save"), role="strong"), text(".")),
            Node("Group", text("Second paragraph.")),
            Node("Group", Node("Button", text("Copy")), code("secret = 1", "more = 2")),
            Node("List", Node("ListItem", text("1. "), Node("Group", text("First item"))),
                 Node("ListItem", text("2. "), code("name"), text(" is second"))),
            Node("Group", text("plain fence"), classes="epitaxy-codeblock relative"),
            Node("Group", text("named fence"), name="python code"),
            Node("Table", text("cell")),
            classes="prose")
        self.assertEqual([p for p, _ in clean(reply_markdown(reply))],
                         ["Title.", "Edit config.json and save.", "Second paragraph.",
                          "First item.", "name is second."])


if __name__ == "__main__":
    unittest.main()
