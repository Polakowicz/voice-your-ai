"""Notes that Claude Code saves as thinking while it works.

Hooks don't pass these on, so they are read from the chat files in the user's .claude folder.
The format of those files isn't documented: anything unfamiliar is skipped.
"""
import json
import threading
import time
from datetime import datetime

from queue_rules import NOTE, Item
from sources.claude_code import settings_file

FRESH = 60    # seconds; older notes are history, for example copied into a continued chat
ACTIVE = 600  # chats that changed this recently are checked every time, the others every few seconds
SCAN = 5


def chats_folder():
    return settings_file().with_name("projects")


def read_notes(row):
    """The notes in one line of a chat file, as (id, text)."""
    if row.get("type") != "assistant" or row.get("isSidechain"):  # a side chain is a helper agent
        return []
    if not 0 <= time.time() - datetime.fromisoformat(row["timestamp"]).timestamp() + 5 < FRESH:
        return []
    message = row["message"]
    texts = [b["thinking"].strip() for b in message["content"] if b.get("type") == "thinking"]
    return [((message.get("id"), text), text) for text in texts if text]


class Chats:
    """Follows new lines in chat files. Everything written before the start is ignored."""

    def __init__(self, root=None):
        self.root = root or chats_folder()
        self.offsets, self.changed, self.seen = {}, {}, set()
        self._scanned = time.monotonic()
        for path in self._files():
            try:
                self.offsets[path] = path.stat().st_size
                self.changed[path] = path.stat().st_mtime
            except OSError:
                pass

    def _files(self):
        return list(self.root.glob("*/*.jsonl"))  # helper agents have files in deeper folders

    def poll(self):
        """New (chat, text) entries, oldest first."""
        if time.monotonic() - self._scanned > SCAN:
            paths, self._scanned = self._files(), time.monotonic()
        else:
            paths = [p for p, when in self.changed.items() if time.time() - when < ACTIVE]
        found = []
        for path in paths:
            try:
                self._read(path, found)
            except OSError:
                continue  # locked or just deleted
        return [(chat, text) for _, chat, text in sorted(found, key=lambda e: e[0])]

    def _read(self, path, found):
        offset, size = self.offsets.get(path, 0), path.stat().st_size
        if size == offset:
            return
        self.changed[path] = time.time()
        with path.open("rb") as file:
            file.seek(offset if offset < size else 0)
            while (line := file.readline()).endswith(b"\n"):  # a half-written line is read next time
                self.offsets[path] = file.tell()
                if b'"thinking"' not in line:
                    continue
                try:
                    row = json.loads(line)
                    for key, text in read_notes(row):
                        if key not in self.seen:
                            self.seen.add(key)
                            found.append((row["timestamp"], path.stem, text))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue


def follow(player, settings, stopped):
    """Runs until the stopped event is set."""
    chats = None
    while not stopped.wait(0.5):
        if not settings["read_notes"] or not settings["apps"]["claude_code"]:
            chats = None
            continue
        if chats is None:
            chats = Chats()
        for chat, text in chats.poll():
            player.submit(Item(text, "claude_code", chat, NOTE))


def start(player, settings):
    stopped = threading.Event()
    threading.Thread(target=follow, args=(player, settings, stopped), daemon=True).start()
    return stopped
