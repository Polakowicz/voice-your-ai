"""Claude Code hooks, Codex session files and the ChatGPT window, with made-up examples."""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import support
import hotkeys
from queue_rules import FINAL, NOTE, PROGRESS, QUESTION
from server import bind, make_handler
from sources import claude_code, claude_notes
from sources.chatgpt_chat import Node, Page, Turn, nodes
from sources.codex import Sessions


class FakePlayer:
    def __init__(self):
        self.items, self.prompts, self.stopped = [], [], []

    def stop(self, chat=None):
        self.stopped.append(chat)

    def submit(self, item):
        self.items.append((item.app, item.chat, item.kind, item.text))
        return True

    def prompt(self, app, chat):
        self.prompts.append((app, chat))


def temp():
    return Path(tempfile.mkdtemp(dir=support.DATA.name))


class HookSetupTests(unittest.TestCase):
    OTHER = {"type": "command", "command": "other.exe"}

    def setUp(self):
        self.file = temp() / "settings.json"

    def read(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_new_file(self):
        claude_code.connect(self.file)
        self.assertTrue(claude_code.connected(self.file))
        claude_code.disconnect(self.file)
        self.assertEqual(self.read(), {})

    def test_keeps_everything_else(self):
        before = {"model": "opus", "note": "zażółć",
                  "hooks": {"Stop": [{"hooks": [self.OTHER]}], "PreToolUse": [{"matcher": "Bash", "hooks": [self.OTHER]}]}}
        self.file.write_text(json.dumps(before), encoding="utf-8")
        claude_code.connect(self.file)
        claude_code.connect(self.file)
        after = self.read()
        self.assertEqual(len(after["hooks"]["Stop"]), 2)
        self.assertEqual(after["hooks"]["PreToolUse"][:-1], before["hooks"]["PreToolUse"])
        claude_code.disconnect(self.file)
        self.assertEqual(self.read(), before)

    def test_unreadable_file_is_left_alone(self):
        for content in ("{ broken", "[]", '{"hooks": {"Stop": "odd"}}'):
            self.file.write_text(content)
            with self.subTest(content=content), self.assertRaises(claude_code.ConnectError):
                claude_code.connect(self.file)
            self.assertEqual(self.file.read_text(), content)
            self.assertFalse(claude_code.connected(self.file))


class HookTests(unittest.TestCase):
    """Runs the real hook script against the real server."""

    @classmethod
    def setUpClass(cls):
        cls.player, cls.data = FakePlayer(), temp()
        messages = claude_code.Messages(cls.player)
        cls.server = bind(0, make_handler(cls.player, "secret", messages))
        cls.port = cls.server.server_port
        (cls.data / "token").write_text("secret")

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def hook(self, event, progress=True):
        (self.data / "settings.json").write_text(json.dumps({"port": self.port, "read_progress": progress}))
        return self.run_hook(json.dumps(event))

    def run_hook(self, text):
        done = subprocess.run([sys.executable, "-I", str(claude_code.HOOK)], input=text.encode(),
                              capture_output=True, env={**os.environ, "VOICEYOURAI_DATA": str(self.data)})
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def setUp(self):
        self.player.items.clear()
        self.player.prompts.clear()

    def test_final_and_prompt(self):
        self.hook({"hook_event_name": "Stop", "session_id": "s", "last_assistant_message": "Gotowe, zażółć."})
        self.hook({"hook_event_name": "UserPromptSubmit", "session_id": "s", "prompt": "private"})
        self.assertEqual(self.player.items, [("claude_code", "s", FINAL, "Gotowe, zażółć.")])
        self.assertEqual(self.player.prompts, [("claude_code", "s")])

    def test_progress_parts_out_of_order(self):
        part = {"hook_event_name": "MessageDisplay", "session_id": "s", "message_id": "m"}
        self.hook({**part, "index": 1, "final": True, "delta": "second."})
        self.assertEqual(self.player.items, [])
        self.hook({**part, "index": 0, "final": False, "delta": "First\n"})
        self.assertEqual(self.player.items, [("claude_code", "s", PROGRESS, "First\nsecond.")])

    def test_questions(self):
        asked = {"questions": [{"question": "Which color?", "options": [{"label": "Red"}, {"label": "Blue"}]}]}
        event = {"session_id": "s", "tool_name": "AskUserQuestion", "tool_input": asked}
        self.hook({**event, "hook_event_name": "PreToolUse"})
        self.hook({**event, "hook_event_name": "PostToolUse"})
        self.hook({**event, "hook_event_name": "PreToolUse", "tool_name": "Bash"})
        self.assertEqual(self.player.items, [("claude_code", "s", QUESTION, "Which color?\n\n- Red\n\n- Blue")])
        self.assertEqual(self.player.stopped, [("claude_code", "s")])

    def test_progress_off_and_helpers_ignored(self):
        event = {"hook_event_name": "MessageDisplay", "session_id": "s", "message_id": "m", "index": 0,
                 "final": True, "delta": "x"}
        self.hook(event, progress=False)
        self.hook({**event, "agent_id": "helper"})
        self.assertEqual(self.player.items, [])

    def test_never_disturbs_claude(self):
        self.run_hook("garbage")
        (self.data / "settings.json").write_text('{"port": 1}')
        self.run_hook('{"hook_event_name": "Stop", "last_assistant_message": "x"}')

    def test_wrong_token_refused(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port)
        connection.request("POST", "/speak", '{"text": "x"}', {"X-Voice-Token": "wrong"})
        self.assertEqual(connection.getresponse().status, 403)
        self.assertEqual(self.player.items, [])

    def test_bad_requests(self):
        for path, body, code in (("/speak", "{}", 400), ("/speak", "oops", 400), ("/nothing", "{}", 404)):
            connection = http.client.HTTPConnection("127.0.0.1", self.port)
            connection.request("POST", path, body, {"X-Voice-Token": "secret"})
            self.assertEqual(connection.getresponse().status, code)

    def test_port_in_use(self):
        self.assertIsNone(bind(self.port, None))


class CodexTests(unittest.TestCase):
    def setUp(self):
        self.root = temp()
        self.day = self.root / datetime.now().strftime("%Y/%m/%d")
        self.day.mkdir(parents=True)

    def chat(self, name, source="vscode", folder=None):
        path = (folder or self.day) / f"rollout-{name}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"payload": {"source": source}}) + "\n")
        return path

    def row(self, number, phase="commentary", role="assistant", text="Hello."):
        payload = {"id": str(number), "type": "message", "role": role, "phase": phase,
                   "content": [{"type": "output_text", "text": text}]}
        return json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(),
                           "type": "response_item", "payload": payload}) + "\n"

    def add(self, path, text):
        time.sleep(0.002)
        with path.open("a", encoding="utf-8") as file:
            file.write(text)

    def test_follows_new_messages_only(self):
        a = self.chat("a")
        old = self.chat("old", folder=self.root / "2020/01/01")
        self.add(a, self.row(0))
        sessions = Sessions(self.root)
        b = self.chat("b")
        self.add(b, self.row(1, text="Pracuję."))
        self.add(a, self.row(2, "final_answer"))
        self.add(a, self.row(2, "final_answer"))
        self.add(a, self.row(3, None, "user"))
        self.add(a, '{"type": "event_msg", "payload": {"type": "message"}}\nnot json "message"\n')
        self.add(self.chat("helper", {"subagent": "x"}), self.row(4))
        self.add(old, self.row(5, "final_answer"))
        self.assertEqual(sessions.poll(), [
            ("rollout-b", "assistant", PROGRESS, "Pracuję."), ("rollout-a", "assistant", FINAL, "Hello."),
            ("rollout-a", "user", None, ""), ("rollout-old", "assistant", FINAL, "Hello.")])
        self.assertEqual(sessions.poll(), [])

    def test_half_written_line(self):
        a, line = self.chat("a"), self.row(1)
        sessions = Sessions(self.root)
        self.add(a, line[:40])
        self.assertEqual(sessions.poll(), [])
        self.add(a, line[40:])
        self.assertEqual(len(sessions.poll()), 1)


YOU, SAID, COPY = Node("You said:"), Node("ChatGPT said:"), Node("Copy", True)


def talk(question, answer, *end):
    return [YOU, Node(question), SAID, *([Node(answer)] if answer else []), *end]


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.root = temp() / "projects"
        self.file = self.root / "C--work" / "chat-1.jsonl"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(self.line("old note"), encoding="utf-8")

    def line(self, text, kind="thinking", age=0, number="m1", **extra):
        when = datetime.fromtimestamp(time.time() - age, timezone.utc).isoformat().replace("+00:00", "Z")
        return json.dumps({"type": "assistant", "timestamp": when, **extra,
                           "message": {"id": number, "content": [{"type": kind, kind: text}]}}) + "\n"

    def add(self, *lines, file=None):
        with (file or self.file).open("a", encoding="utf-8") as f:
            f.write("".join(lines))

    def test_reads_only_new_notes(self):
        chats = claude_notes.Chats(self.root)
        self.assertEqual(chats.poll(), [])
        self.add(self.line("Zażółć, next step."), self.line("", number="m2"), self.line("A normal message", "text"),
                 self.line("From a helper", isSidechain=True), self.line("From yesterday", age=86400),
                 '{"type": "user", "message": {"content": "thinking"}}\n', '{"thinking" broken\n',
                 '{"type": "assistant", "timestamp": 5, "message": "thinking", "thinking": 1}\n', self.line("Last one."))
        self.assertEqual(chats.poll(), [("chat-1", "Zażółć, next step."), ("chat-1", "Last one.")])
        self.assertEqual(chats.poll(), [])

    def test_half_written_line(self):
        chats, line = claude_notes.Chats(self.root), self.line("Whole note")
        self.add(line[:40])
        self.assertEqual(chats.poll(), [])
        self.add(line[40:])
        self.assertEqual(chats.poll(), [("chat-1", "Whole note")])

    def test_new_and_continued_chats(self):
        chats, note = claude_notes.Chats(self.root), self.line("Once only")
        self.add(note)
        self.assertEqual(len(chats.poll()), 1)
        helper = self.root / "C--work" / "chat-2" / "subagents"
        helper.mkdir(parents=True)
        self.add(self.line("Helper"), file=helper / "agent-1.jsonl")
        self.add(note, self.line("In the new chat", number="m9"), file=self.file.with_name("chat-2.jsonl"))
        chats._scanned -= claude_notes.SCAN + 1
        self.assertEqual(chats.poll(), [("chat-2", "In the new chat")])

    def test_follows_the_switch(self):
        player, stopped = FakePlayer(), threading.Event()
        settings = {"read_notes": False, "apps": {"claude_code": True}}

        def wait_for(count):
            until = time.monotonic() + 5
            while len(player.items) < count and time.monotonic() < until:
                time.sleep(0.05)

        with mock.patch.object(claude_notes, "chats_folder", return_value=self.root):
            thread = threading.Thread(target=claude_notes.follow, args=(player, settings, stopped))
            thread.start()
            try:
                self.add(self.line("While off"))
                time.sleep(0.7)
                settings["read_notes"] = True
                time.sleep(1.2)
                self.add(self.line("While on"))
                wait_for(1)
            finally:
                stopped.set()
                thread.join(5)
        self.assertEqual(player.items, [("claude_code", "chat-1", NOTE, "While on")])


class ChatGPTTests(unittest.TestCase):
    def results(self, *pages):
        turn = Turn()
        return [r for r in (turn.update(Page(p)) for p in pages) if r]

    def test_reply_in_polish_and_english(self):
        old = talk("Question", "Answer.", COPY)
        busy = [YOU, Node("Question"), Node("ChatGPT powiedział:"), Node("Odpowiedź."),
                Node("Zatrzymaj generowanie", True)]
        done = [*busy[:4], Node("Kopiuj", True)]
        self.assertEqual(self.results(old, old, busy, done, done, done), ["Odpowiedź."])

    def test_history_is_silent(self):
        old = talk("Question", "Answer.", COPY)
        self.assertEqual(self.results(old, old, old), [])
        self.assertEqual(self.results([], old, old, old), [])

    def test_question_is_never_read(self):
        self.assertEqual(Page([YOU, Node("Private"), COPY]).complete, "")

    def test_instant_second_reply_and_going_back(self):
        one = talk("Q", "Answer.", COPY)
        two = one + talk("Next", "Fast answer.", COPY)
        self.assertEqual(self.results(one, two, two, two, one, one, one), ["Fast answer."])

    def test_first_reply_of_a_new_chat(self):
        done = talk("Q", "Answer.", COPY)
        self.assertEqual(self.results([], done[:2], done[:2], done, done, done), ["Answer."])

    def test_layout_without_labels(self):
        page = Page([Node("Edit message", True), Node("Hello"), COPY, Node("Good response", True)])
        self.assertEqual(page.complete, "Hello")

    def test_text_after_code_is_kept(self):
        page = Page([YOU, Node("Q"), SAID, Node("Before."), Node("\n\n"), Node("python"),
                     Node("Copy code", True), Node("\n\n```\nx = 1\n```\n\n"), Node("After."), COPY])
        from speech_text import clean
        self.assertEqual([p for p, _ in clean(page.complete)], ["Before.", "After."])

    def test_nodes_from_a_window(self):
        class T:
            def __init__(self, kind, name="", *children, role=""):
                self.kind, self.name, self.children, self.role = kind, name, children, role
        tree = T(50026, "", T(50026, "", T(50020, "Use "), T(50020, "", T(50020, "run"), role="code"), T(50020, " now.")),
                 T(50004, "typed by the person"), T(50000, "Copy code"), T(50020, "", T(50020, "x = 1"), role="code"))
        joined = "".join(n.text for n in nodes(tree) if not n.button)
        self.assertIn("Use `run` now.", joined)
        self.assertIn("```\nx = 1\n```", joined)
        self.assertNotIn("typed", joined)


class HotkeyTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(hotkeys.parse("Ctrl + Shift + F7"), (6, 0x76))
        self.assertEqual(hotkeys.parse("ctrl+alt+r"), (3, ord("R")))
        for bad in ("f7", "shift+a", "ctrl+", "ctrl+f25", "ctrl+ś", "hyper+a", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                hotkeys.parse(bad)

    def test_label(self):
        self.assertEqual((hotkeys.label("ctrl+shift+f7"), hotkeys.label("")), ("Ctrl+Shift+F7", "Not set"))

    def test_f_keys_never_block_letters(self):
        self.assertEqual(hotkeys.typed_letter("ctrl+shift+f9"), "")


if __name__ == "__main__":
    unittest.main()
