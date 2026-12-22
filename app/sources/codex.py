"""Replies from Codex, read from the session files it keeps in the user's .codex folder."""
import json
import logging
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from queue_rules import FINAL, PROGRESS, Item

log = logging.getLogger("voice")
KINDS = {"commentary": PROGRESS, "final_answer": FINAL}


def sessions_folder():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions"


def read_row(row):
    """(role, kind, id, text) for a message, or None for anything else."""
    p = row.get("payload") or {}
    if row.get("type") != "response_item" or p.get("type") != "message":
        return None
    if p.get("role") == "user":
        return "user", None, p.get("id"), ""  # the person's own words are never kept
    if p.get("role") != "assistant" or p.get("status", "completed") != "completed" or p.get("phase") not in KINDS:
        return None
    text = "\n".join(c["text"] for c in p.get("content", []) if c.get("type") == "output_text")
    return ("assistant", KINDS[p["phase"]], p.get("id"), text) if text.strip() else None


class Sessions:
    """Follows new lines in session files. Everything written before the start is ignored."""

    def __init__(self, root=None):
        self.root = root or sessions_folder()
        self.started = time.time() - 0.05
        self.offsets, self.wanted, self.seen = {}, {}, set()
        self._scanned = 0
        for path in self._files():
            try:
                self.offsets[path] = path.stat().st_size
            except OSError:
                pass

    def _files(self):
        return list(self.root.rglob("rollout-*.jsonl"))

    def poll(self):
        """New (chat, role, kind, text) entries, oldest first."""
        found = []
        # Looking through every folder is slow with a long history, so mostly check today's.
        if time.monotonic() - self._scanned > 5:
            paths, self._scanned = self._files(), time.monotonic()
        else:
            today = self.root / datetime.now().strftime("%Y/%m/%d")
            recent = [p for p in self.offsets if p in self.wanted]
            paths = {*recent, *today.glob("rollout-*.jsonl")}
        for path in paths:
            try:
                found += self._read(path)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue  # half-written, locked or unfamiliar; tried again next time
        return [entry[1:] for entry in sorted(found, key=lambda e: e[0])]

    def _read(self, path):
        offset, size = self.offsets.get(path, 0), path.stat().st_size
        if size == offset:
            return []
        found = []
        with path.open("rb") as file:
            if path not in self.wanted:
                first = file.readline()
                if not first.endswith(b"\n"):
                    return []
                # Helper agents have a dictionary here instead of a name.
                self.wanted[path] = isinstance(json.loads(first)["payload"].get("source"), str)
            if not self.wanted[path]:
                self.offsets[path] = size
                return []
            file.seek(offset if offset < size else 0)
            while (line := file.readline()).endswith(b"\n"):
                self.offsets[path] = file.tell()
                if b'"message"' not in line:
                    continue
                try:
                    row = json.loads(line)
                    message = read_row(row)
                    if not message:
                        continue
                    role, kind, number, text = message
                    if datetime.fromisoformat(row["timestamp"]).timestamp() < self.started or number in self.seen:
                        continue
                    if number:
                        self.seen.add(number)
                    found.append((row["timestamp"], path.stem, role, kind, text))
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        return found


def available():
    return sessions_folder().is_dir()


def follow(player, settings, stopped):
    """Runs until the stopped event is set."""
    sessions = None
    while not stopped.wait(0.5):
        if not settings["apps"]["codex"] or not available():
            sessions = None
            continue
        if sessions is None:
            sessions = Sessions()
        for chat, role, kind, text in sessions.poll():
            if role == "user":
                player.prompt("codex", chat)
            else:
                player.submit(Item(text, "codex", chat, kind))


def start(player, settings):
    stopped = threading.Event()
    threading.Thread(target=follow, args=(player, settings, stopped), daemon=True).start()
    return stopped
