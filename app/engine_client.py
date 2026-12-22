"""Starts, uses and stops the engine process."""
import base64
import collections
import json
import logging
import subprocess
import sys
import threading

import numpy as np

import paths

log = logging.getLogger("voice")


class EngineError(Exception):
    pass


class Engine:
    def __init__(self, voices, settings, command=None):
        self.voices, self.settings = voices, settings
        self.command = command or [sys.executable.replace("pythonw.exe", "python.exe"), "-u",
                                   str(paths.APP / "engine.py")]
        self.process = None
        self.state = "unloaded"  # unloaded, loading, loaded or failed
        self.rate = 24000
        self.memory = None
        self._busy = threading.Lock()  # one job at a time
        self._errors = collections.deque(maxlen=30)

    @property
    def loaded(self):
        return self.process is not None and self.process.poll() is None

    def _drain(self, stream):
        for line in stream:
            self._errors.append(line.rstrip())

    def _answer(self):
        line = self.process.stdout.readline()
        if not line:
            raise EngineError("The voice engine stopped")
        return json.loads(line)

    def _start(self):
        if self.loaded:
            return
        self.state = "loading"
        self._errors.clear()
        try:
            self.process = subprocess.Popen(
                self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=self._drain, args=(self.process.stderr,), daemon=True).start()
            answer = self._answer()
            if "fatal" in answer:
                raise EngineError(answer["fatal"])
        except (EngineError, OSError, ValueError, AttributeError) as error:
            log.error("Engine did not start: %s\n%s", error, "\n".join(self._errors))
            self.unload()
            self.state = "failed"
            raise EngineError(str(error)) from error
        self.rate, self.memory, self.state = answer["rate"], answer["memory"], "loaded"

    def load(self):
        with self._busy:
            self._start()

    def _job(self, **job):
        with self._busy:
            self._start()
            job["steps"] = 32 if self.settings["quality"] == "best" else 16
            try:
                self.process.stdin.write(json.dumps(job) + "\n")
                self.process.stdin.flush()
                answer = self._answer()
            except (OSError, ValueError, AttributeError, EngineError) as error:
                self.unload()
                raise EngineError("The voice engine stopped") from error
            if "error" in answer:
                raise EngineError(answer["error"])
            self.memory = answer["memory"]
            return np.frombuffer(base64.b64decode(answer["audio"]), dtype="<i2")

    def speak(self, text, language, app=None, voice=None):
        """Return int16 samples."""
        voice = voice or self.voices.chosen(language, app)
        return self._job(text=text, language=language, speed=self.settings["speed"],
                         clip=str(voice.clip) if voice else None, words=voice.words if voice else "")

    def design(self, instruct, text, language):
        """A new voice from a description such as 'female, low pitch'."""
        return self._job(text=text, language=language, instruct=instruct)

    def unload(self):
        """Safe to call at any time, also while a job is running."""
        process, self.process = self.process, None
        self.state, self.memory = "unloaded", None
        if process:
            process.kill()
            process.wait(5)
            for stream in (process.stdin, process.stdout):
                try:
                    stream.close()
                except OSError:
                    pass
