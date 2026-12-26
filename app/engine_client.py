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


class Unloaded(EngineError):
    """The engine was closed on purpose while it was working."""


class Engine:
    def __init__(self, voices, settings, command=None):
        self.voices, self.settings = voices, settings
        self.command = command or [sys.executable.replace("pythonw.exe", "python.exe"), "-u",
                                   str(paths.APP / "engine.py")]
        self.process = None
        self.state = "unloaded"  # unloaded, loading, loaded or failed
        self.rate = 24000
        self.memory = None
        self.blocked = False  # while the app is stopped, nothing may load the model
        self._busy = threading.Lock()  # one job at a time
        self._change = threading.Lock()  # unload() may run at any moment, from any thread
        self._errors = collections.deque(maxlen=30)

    @property
    def loaded(self):
        process = self.process
        return process is not None and process.poll() is None

    def _drain(self, stream):
        with stream:
            for line in stream:
                self._errors.append(line.rstrip())

    @staticmethod
    def _answer(process):
        line = process.stdout.readline()
        if not line:
            raise EngineError("The voice engine stopped")
        return json.loads(line)

    def _start(self):
        process = self.process
        if process is not None and process.poll() is None:
            return process
        if self.blocked:
            raise Unloaded("VoiceYourAI is stopped. Choose Start on the Home page first.")
        self.state = "loading"
        self.process = process = None
        self._errors.clear()
        try:
            self.process = process = subprocess.Popen(
                self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
            threading.Thread(target=self._drain, args=(process.stderr,), daemon=True).start()
            if self.blocked:  # stopped just now, before there was a process to close
                self.unload()
            answer = self._answer(process)
            if "fatal" in answer:
                raise EngineError(answer["fatal"])
        except (EngineError, OSError, ValueError) as error:
            if self.process is not process:
                raise Unloaded("The voice model was unloaded") from error
            log.error("Engine did not start: %s\n%s", error, "\n".join(self._errors))
            self.unload()
            self.state = "failed"
            raise EngineError(str(error)) from error
        with self._change:
            if self.process is not process:
                raise Unloaded("The voice model was unloaded")
            self.rate, self.memory, self.state = answer["rate"], answer["memory"], "loaded"
        return process

    def load(self):
        with self._busy:
            self._start()

    def _job(self, **job):
        with self._busy:
            process = self._start()
            job["steps"] = 32 if self.settings["quality"] == "best" else 16
            try:
                process.stdin.write(json.dumps(job) + "\n")
                process.stdin.flush()
                answer = self._answer(process)
            except (OSError, ValueError, EngineError) as error:
                if self.process is not process:
                    raise Unloaded("The voice model was unloaded") from error
                self.unload()
                raise EngineError("The voice engine stopped") from error
            if "error" in answer:
                raise EngineError(answer["error"])
            with self._change:
                if self.process is process:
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
        with self._change:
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
