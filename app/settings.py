"""Settings with defaults, checked values and safe saving."""
import json
import logging
import os
import threading
from copy import deepcopy

import paths

log = logging.getLogger("voice")

APPS = {
    "claude_code": "Claude Code",
    "claude_chat": "Claude chat",
    "codex": "Codex",
    "chatgpt_chat": "ChatGPT chat",
}
FAMILY = {"claude_code": "claude", "claude_chat": "claude", "codex": "chatgpt", "chatgpt_chat": "chatgpt"}
HOTKEYS = {
    "replay": "ctrl+shift+f7",
    "pause": "ctrl+shift+f8",
    "stop": "ctrl+shift+f9",
    "mute": "ctrl+shift+f10",
    "turn_off": "ctrl+shift+f6",
    "read_copied": "ctrl+shift+f11",
    "next_voice": "",
}

# name: (default, allowed values). A tuple is a list of choices, a range() or
# (low, high) pair of floats is a span, and a type is any value of that type.
CHOICES = {
    "quality": ("best", "fast"),
    "code": ("skip", "announce", "read"),
    "tables": ("skip", "announce", "read"),
    "links": ("skip", "read"),
    "length": ("full", "paragraph", "minute"),
    "overlap": ("queue", "newest", "latest", "open"),
    "appearance": ("system", "light", "dark"),
}
SPANS = {"volume": (0.0, 1.0), "speed": (0.7, 1.5), "unload_minutes": (0, 1440), "port": (1024, 65535)}
DEFAULTS = {
    "port": 8766,
    "volume": 0.8,
    "speed": 1.0,
    "quality": "best",
    "unload_minutes": 10,  # 0 keeps the model loaded
    "load_at_start": False,
    "read_final": True,
    "read_progress": False,
    "read_notes": False,
    "read_questions": True,
    "code": "skip",
    "tables": "skip",
    "links": "skip",
    "length": "full",
    "overlap": "queue",
    "announce_app": False,
    "read_on_copy": False,
    "voice_per_app": False,
    "pinned": False,
    "appearance": "system",
    "languages": ["en"],
    "voices": {},  # language: voice id
    "app_voices": {"claude": {}, "chatgpt": {}},
    "apps": {app: True for app in APPS},
    "hotkeys": dict(HOTKEYS),
}


def _strings(value):
    return isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())


def check(name, value):
    """Return a safe value for one setting, or raise ValueError."""
    if name not in DEFAULTS:
        raise ValueError(f"Unknown setting: {name}")
    default = DEFAULTS[name]
    if name in CHOICES:
        if value in CHOICES[name]:
            return value
    elif name in SPANS:
        low, high = SPANS[name]
        if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
            return type(default)(value)
    elif isinstance(default, bool):
        if isinstance(value, bool):
            return value
    elif name == "languages":
        from languages import LANGUAGES
        if isinstance(value, list):
            kept = [code for code in LANGUAGES if code in value]
            if kept:
                return kept
    elif name == "apps":
        if isinstance(value, dict):
            return {app: bool(value.get(app, True)) for app in APPS}
    elif name == "hotkeys":
        if _strings(value):
            return {action: value.get(action, key) for action, key in HOTKEYS.items()}
    elif name == "app_voices":
        if isinstance(value, dict):
            return {f: dict(value[f]) if _strings(value.get(f)) else {} for f in default}
    elif name == "voices" and _strings(value):
        return dict(value)
    raise ValueError(f"Bad value for {name}: {value!r}")


class Settings:
    def __init__(self, path=None):
        self.path = path or paths.SETTINGS
        self._lock = threading.RLock()
        self._values = deepcopy(DEFAULTS)
        self._watchers = []
        self.is_new = not self.path.exists()
        try:
            stored = {} if self.is_new else json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(stored, dict):
                raise ValueError("not a settings file")
        except (OSError, ValueError):
            log.exception("Settings could not be read; keeping a copy and using defaults")
            os.replace(self.path, self.path.with_suffix(".broken.json"))
            stored = {}
        for name, value in stored.items():
            try:
                self._values[name] = check(name, value)
            except ValueError as error:
                log.warning("%s. Using the default.", error)

    def __getitem__(self, name):
        with self._lock:
            return deepcopy(self._values[name])

    def __setitem__(self, name, value):
        value = check(name, value)
        with self._lock:
            if self._values[name] == value:
                return
            self._values[name] = value
            self._save()
        for watcher in list(self._watchers):
            watcher(name, value)

    def put(self, name, key, value):
        """Change one entry of a setting that holds several."""
        with self._lock:
            whole = self[name]
            whole[key] = value
            self[name] = whole

    def watch(self, callback):
        self._watchers.append(callback)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".new")
        temporary.write_text(json.dumps(self._values, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)  # never leaves a half-written file
