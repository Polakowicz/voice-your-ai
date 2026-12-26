"""Shared test helpers. Tests never touch the person's own data, speakers or graphics card."""
import os
import sys
import tempfile
import time
from pathlib import Path

DATA = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["VOICEYOURAI_DATA"] = DATA.name
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))

import numpy as np

from settings import Settings


def new_settings(**values):
    settings = Settings(Path(tempfile.mkdtemp(dir=DATA.name)) / "settings.json")
    for name, value in values.items():
        settings[name] = value
    return settings


def wait_for(condition, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.005)
    return False


class FakeEngine:
    """Every piece becomes a second of constant sound, numbered in order."""
    rate = 24000

    def __init__(self):
        self.state, self.memory, self.spoken, self.delay = "unloaded", None, [], 0
        self.blocked = False

    @property
    def loaded(self):
        return self.state == "loaded"

    def load(self):
        if self.blocked:
            from engine_client import Unloaded
            raise Unloaded("stopped")
        self.state = "loaded"

    def unload(self):
        self.state = "unloaded"

    def speak(self, text, language, app=None, voice=None):
        from engine_client import EngineError
        self.load()
        time.sleep(self.delay)
        if "explode" in text:
            raise EngineError("boom")
        self.spoken.append(text)
        return np.full(self.rate, len(self.spoken) * 100, dtype="int16")


class FakeSpeakers:
    """Records which pieces were heard."""

    def __init__(self):
        self.heard, self.blocks, self.pace = [], 0, 0.001

    def __call__(self, rate):
        return self

    def write(self, block):
        value = int(block[0, 0])
        if not self.heard or self.heard[-1] != value or self.blocks % 20 == 0:
            self.heard.append(value)
            self.blocks = 0
        self.blocks += 1
        time.sleep(self.pace)

    def stop(self):
        pass

    def abort(self):
        self.blocks = 0

    close = stop
