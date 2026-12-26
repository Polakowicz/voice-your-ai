"""Queue and playback. One thread generates speech, another plays it, so there are no gaps."""
import logging
import threading
import time
from collections import deque

from engine_client import EngineError, Unloaded
from queue_rules import COPIED, FINAL, MANUAL, NOTE, PROGRESS, QUESTION, UPDATES, Item, OpenChat, arrange
from settings import APPS, FAMILY
from speech_text import chunks

log = logging.getLogger("voice")
WANTED = {FINAL: "read_final", PROGRESS: "read_progress", NOTE: "read_notes", QUESTION: "read_questions"}
AHEAD = 3            # pieces generated ahead of the one playing
SAME_REPLY = 90      # seconds in which an identical text counts as the same reply


class Job:
    """One reply. Audio is kept until the next reply, so that it can be replayed."""

    def __init__(self, item, pieces):
        self.item, self.pieces = item, pieces
        self.audio = []      # one entry per piece; None if it could not be generated
        self.position = 0    # piece being played
        self.restart = self.cancelled = False
        self.test = item.voice is not None  # voice tests are not replies, so replay ignores them

    @property
    def generated(self):
        return len(self.audio) == len(self.pieces)

    def preview(self):
        return " ".join(text for _, text in self.pieces[:3])[:160]


def open_speakers(rate):
    import sounddevice as sd
    sd._terminate()  # refreshes the device list, so newly connected headphones are found
    sd._initialize()
    stream = sd.OutputStream(samplerate=rate, channels=1, dtype="int16")
    stream.start()
    return stream


class Player:
    def __init__(self, engine, settings, speakers=open_speakers):
        self.engine, self.settings, self.speakers = engine, settings, speakers
        self.open_chat = OpenChat()
        self.playing = self.last = None
        self.waiting = []
        self.paused = False
        self.muted = False    # speech goes on without sound
        self.stopped = False  # nothing is read and the model stays unloaded
        self.held = False  # silent while the microphone records
        self.error = None
        self.start_delay = None  # seconds from arrival to sound, for the last reply
        self._recent = deque(maxlen=50)
        self._warm = False
        self._used = time.monotonic()
        self._closed = False
        self._change = threading.Condition(threading.RLock())
        self._threads = [threading.Thread(target=t, daemon=True) for t in (self._generate, self._play)]
        for thread in self._threads:
            thread.start()

    # Incoming replies

    def submit(self, item):
        """Queue a reply if the settings want it. Returns whether it was queued."""
        s = self.settings
        if item.kind in WANTED:
            if not s["apps"].get(item.app, False):
                return False
            if not s[WANTED[item.kind]]:
                return False
        with self._change:
            if self.stopped or self._repeated(item):
                return False
        pieces = chunks(item.text, [item.language] if item.language else s["languages"], s["code"], s["tables"], s["links"],
                        "full" if item.kind == MANUAL else s["length"])
        if not pieces:
            return False
        if s["announce_app"] and item.app:
            pieces.insert(0, (pieces[0][0], APPS[item.app] + "."))
        job = Job(item, pieces)
        with self._change:
            if self.stopped:
                return False
            jobs = {id(j.item): j for j in self.waiting} | {id(item): job}
            order, cut = arrange(s["overlap"], self.playing and self.playing.item,
                                 [j.item for j in self.waiting], item, self.open_chat.includes)
            self.waiting = [jobs[id(i)] for i in order]
            if cut and self.playing:
                self._finish(self.playing)
            self._change.notify_all()
            return job in self.waiting

    def _repeated(self, item):
        """True when this reply already came in, as progress or from another source."""
        if item.kind == MANUAL:
            return False
        now, words = time.monotonic(), " ".join(item.text.split())
        for old_words, old, when in self._recent:
            if old_words != words or now - when > SAME_REPLY:
                continue
            if item.kind == COPIED:
                return True
            if old.key == item.key and old.kind in UPDATES and item.kind == FINAL:
                for job in filter(None, [self.playing, *self.waiting]):
                    if job.item is old:
                        old.kind = FINAL  # so that other chats' progress cannot cut it off
                return True
            if old.app != item.app and FAMILY.get(old.app) == FAMILY.get(item.app):
                return True
        self._recent.append((words, item, now))
        return False

    def prompt(self, app, chat):
        """The person wrote a new message: drop that chat's old speech and get ready."""
        self.open_chat.wrote(app, chat)
        self.stop((app, chat))
        if self.settings["apps"].get(app):
            with self._change:
                self._warm = not self.stopped
                self._change.notify_all()

    # Controls

    def _done(self, job):
        self.playing = None
        if not job.test:
            self.last = job

    def _finish(self, job):
        job.cancelled = True
        if self.playing is job:
            self._done(job)
        self._change.notify_all()

    def skip(self):
        with self._change:
            self.paused = False
            if self.playing:
                self._finish(self.playing)

    def stop(self, chat=None):
        """Skip everything, or only one (app, chat)."""
        with self._change:
            self.waiting = [j for j in self.waiting if chat and j.item.key != chat]
            if self.playing and (chat is None or self.playing.item.key == chat):
                self.paused = False
                self._finish(self.playing)
            elif chat is None:
                self.paused = False
            self._change.notify_all()

    def play_sound(self, samples, name):
        """Play a finished recording at once, for listening before saving a voice."""
        job = Job(Item(name, kind=MANUAL), [("", name)])
        job.audio, job.test = [samples], True
        with self._change:
            self.waiting.insert(0, job)
            self.paused = False
            if self.playing:
                self._finish(self.playing)
            self._change.notify_all()

    def hold(self, on):
        """Keep quiet while the microphone records."""
        with self._change:
            self.held = on
            self._change.notify_all()

    def pause(self, on=None):
        with self._change:
            if self.playing or self.paused:
                self.paused = not self.paused if on is None else on
            self._change.notify_all()
            return self.paused

    def mute(self, on=None):
        """Silence the sound only, so that unmuting continues the reply being read."""
        with self._change:
            self.muted = not self.muted if on is None else on
            return self.muted

    def replay(self):
        """Start the current reply again, or repeat the last one."""
        with self._change:
            if self.stopped:
                return False
            self.paused = False
            if self.playing:
                self.playing.restart = True
            elif self.last:
                job = Job(Item(self.last.item.text, self.last.item.app, self.last.item.chat, FINAL),
                          self.last.pieces)
                job.audio = self.last.audio[:]
                self.waiting.insert(0, job)
            else:
                return False
            self._change.notify_all()
            return True

    def remove(self, job):
        with self._change:
            self.waiting = [j for j in self.waiting if j is not job]
            self._change.notify_all()

    def turn_off(self):
        """Stop reading, ignore new replies and keep the graphics memory free until turned on."""
        with self._change:
            self.stopped = self.engine.blocked = True
            self._warm = False
            self.stop()
        self.engine.unload()
        self.error = None

    def turn_on(self):
        """Accept replies. The model loads now or when it is first needed, as the settings say."""
        with self._change:
            self.stopped = self.engine.blocked = False
        if self.settings["load_at_start"]:
            self.load_engine()

    def load_engine(self):
        with self._change:
            if self.stopped:
                return
            self.error = None
            self._warm = True
            self._change.notify_all()

    def restart_engine(self):
        self.stop()
        self.engine.unload()
        self.load_engine()

    def close(self):
        with self._change:
            self._closed = True
            self.stop()
        self.engine.unload()

    def snapshot(self):
        with self._change:
            job = self.playing
            return {
                "muted": self.muted,
                "state": "stopped" if self.stopped else "paused" if self.paused else
                         "speaking" if job and job.position < len(job.audio) else
                         "preparing" if job else "ready",
                "playing": job, "waiting": list(self.waiting), "last": self.last,
                "progress": (job.position / len(job.pieces)) if job else 0,
                "text": job.pieces[min(job.position, len(job.pieces) - 1)][1] if job else "",
                "engine": self.engine.state, "memory": self.engine.memory,
                "error": self.error, "start_delay": self.start_delay,
            }

    # Threads

    def _next_piece(self):
        """The most urgent job that needs audio, or None."""
        playing = self.playing
        if playing and not playing.generated:
            return playing if len(playing.audio) < playing.position + AHEAD else None
        if self.waiting and len(self.waiting[0].audio) < min(AHEAD, len(self.waiting[0].pieces)):
            return self.waiting[0]
        return None

    def _generate(self):
        while True:
            with self._change:
                job = self._next_piece()
                if self._closed:
                    return
                if job is None and not self._warm:
                    idle = time.monotonic() - self._used
                    limit = self.settings["unload_minutes"] * 60
                    if self.playing or self.waiting:
                        self._used = time.monotonic()
                    elif limit and idle > limit and self.engine.loaded:
                        log.info("Idle, freeing graphics memory")
                        self.engine.unload()
                    self._change.wait(1)
                    continue
                self._warm = False
                number = len(job.audio) if job else None
            try:
                if job is None:
                    self.engine.load()
                else:
                    language, text = job.pieces[number]
                    started = time.monotonic()
                    samples = self.engine.speak(text, language, job.item.app, job.item.voice)
                    log.info("%s, %d chars: %.1fs audio in %.2fs", language, len(text),
                             len(samples) / self.engine.rate, time.monotonic() - started)
                    self.error = None
            except Unloaded:
                samples = None
            except (EngineError, OSError) as error:
                samples = None
                if not (self._closed or job and job.cancelled):
                    log.error("Could not generate speech: %s", error)
                    self.error = str(error)
            with self._change:
                self._used = time.monotonic()
                if job:
                    job.audio.append(samples)
                    if samples is None and self.engine.state == "failed":
                        job.audio += [None] * (len(job.pieces) - len(job.audio))  # no point in retrying each piece
                self._change.notify_all()

    def _play(self):
        stream = None

        def close(now):
            nonlocal stream
            if stream:
                try:
                    stream.abort() if now else stream.stop()
                    stream.close()
                except Exception:
                    log.exception("Closing audio failed")
                stream = None

        while True:
            with self._change:
                if self._closed:
                    return close(True)
                if self.playing is None:
                    if not self.waiting:
                        close(False)
                        self._change.wait()
                        continue
                    self.playing = self.waiting.pop(0)
                    self._change.notify_all()
                job = self.playing
                if job.restart:
                    job.restart, job.position = False, 0
                if job.position >= len(job.pieces):
                    self._done(job)
                    continue
                if self.paused or self.held or job.position >= len(job.audio):
                    if self.paused or self.held:
                        close(True)
                    self._change.wait()
                    continue
                samples = job.audio[job.position]
                if job.position == 0:
                    self.start_delay = time.monotonic() - job.item.arrived
            finished = True
            try:
                block = self.engine.rate // 20
                start = 0
                while samples is not None and start < len(samples):
                    if job.cancelled or job.restart or self._closed:
                        close(True)
                        finished = False
                        break
                    if self.paused or self.held:
                        close(True)
                        with self._change:
                            self._change.wait(0.2)
                        continue
                    if stream is None:
                        stream = self.speakers(self.engine.rate)
                    piece = samples[start:start + block] * (0 if self.muted else self.settings["volume"])
                    stream.write(piece.astype("int16").reshape(-1, 1))
                    start += block
            except Exception as error:
                log.exception("Could not play sound")
                close(True)
                with self._change:
                    self.error = f"Couldn't play sound: {error}"
                    self._finish(job)
                continue
            with self._change:
                if finished and not job.restart:
                    job.position += 1
                self._change.notify_all()
