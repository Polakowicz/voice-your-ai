"""Replies from Claude Code, through its hooks."""
import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path

from queue_rules import FINAL, PROGRESS, QUESTION, Item

ASKING = "AskUserQuestion|ExitPlanMode"  # tools that wait for the person
EVENTS = {"Stop": None, "UserPromptSubmit": None, "MessageDisplay": None, "PreToolUse": ASKING, "PostToolUse": ASKING}
HOOK = Path(__file__).with_name("hook.py")


class ConnectError(Exception):
    """A problem to show to the person, in plain words."""


def settings_file():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json"


def _ours(hook):
    return any(Path(str(a)) == HOOK for a in hook.get("args", []))


def _read(path):
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        for groups in data.get("hooks", {}).values():
            for group in groups:
                for hook in group["hooks"]:
                    hook.get("args")
        return data
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as error:
        raise ConnectError(f"Claude Code's settings file couldn't be read, so it wasn't changed: {path}") from error


def _without_ours(data):
    hooks = {}
    for event, groups in data.get("hooks", {}).items():
        kept = []
        for group in groups:
            others = [h for h in group["hooks"] if not _ours(h)]
            if others or not group["hooks"]:
                kept.append({**group, "hooks": others})
        if kept or not groups:
            hooks[event] = kept
    data = {**data, "hooks": hooks}
    if not hooks:
        del data["hooks"]
    return data


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name("settings.before-voiceyourai.json"))
    temporary = path.with_name("settings.json.new")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def connected(path=None):
    try:
        hooks = _read(path or settings_file()).get("hooks", {})
    except ConnectError:
        return False
    return all(any(_ours(h) for g in hooks.get(e, []) for h in g["hooks"]) for e in EVENTS)


def connect(path=None, python=None):
    path = path or settings_file()
    data = _without_ours(_read(path))
    python = python or Path(sys.executable).with_name("pythonw.exe")
    for event, matcher in EVENTS.items():
        group = {"matcher": matcher} if matcher else {}
        data.setdefault("hooks", {}).setdefault(event, []).append({**group, "hooks": [{
            "type": "command", "command": Path(python).as_posix(), "args": ["-I", HOOK.as_posix()],
            "async": True, "timeout": 10}]})
    _write(path, data)


def disconnect(path=None):
    path = path or settings_file()
    data = _read(path)
    cleaned = _without_ours(data)
    if cleaned != data:
        _write(path, cleaned)


def question(tool, details):
    """What to say while Claude Code waits for an answer."""
    if tool == "ExitPlanMode":
        return "The plan is ready for your approval."
    parts = []
    for entry in details["questions"]:
        parts.append(entry["question"])
        parts += [f"- {option['label']}" for option in entry.get("options", [])]
    return "\n\n".join(parts)


class Messages:
    """Turns hook events into replies. Parts of a message can arrive out of order."""

    def __init__(self, player):
        self.player, self.parts, self._lock = player, {}, threading.Lock()

    def event(self, data):
        name, chat = data.get("hook_event_name"), str(data.get("session_id", ""))
        if name == "UserPromptSubmit":
            self.player.prompt("claude_code", chat)
        elif name == "Stop":
            text = data.get("last_assistant_message") or ""
            if text.strip():
                self.player.submit(Item(text, "claude_code", chat, FINAL))
        elif name == "PreToolUse" and data["tool_name"] in ASKING.split("|"):
            self.player.submit(Item(question(data["tool_name"], data.get("tool_input", {})), "claude_code", chat, QUESTION))
        elif name == "PostToolUse" and data["tool_name"] in ASKING.split("|"):
            self.player.stop(("claude_code", chat))  # answered, so stop reading the choices
        elif name == "MessageDisplay":
            text = self._collect(str(data["message_id"]), int(data["index"]), bool(data["final"]),
                                 data.get("delta") or "")
            if text and text.strip():
                self.player.submit(Item(text, "claude_code", chat, PROGRESS))

    def _collect(self, message, index, final, delta):
        with self._lock:
            now = time.monotonic()
            self.parts = {m: p for m, p in self.parts.items() if now - p["at"] < 600}
            entry = self.parts.setdefault(message, {"text": {}, "last": None, "at": now})
            entry["text"][index], entry["at"] = delta, now
            if final:
                entry["last"] = index
            if entry["last"] is None or len(entry["text"]) <= entry["last"]:
                return None
            del self.parts[message]
            return "".join(entry["text"][i] for i in sorted(entry["text"]))
