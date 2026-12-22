"""The person's voices. Each is a folder with clip.wav and voice.json."""
import json
import logging
import re
import shutil
import uuid
import wave

import numpy as np

import paths
from languages import LANGUAGES
from settings import FAMILY

RATE = 24000
SHORTEST, LONGEST = 3.0, 10.0  # seconds that the speech model works best with
log = logging.getLogger("voice")


class VoiceError(Exception):
    """A problem to show to the person, in plain words."""


def read_audio(path):
    """Decode any common audio file to mono float32 at 24 kHz."""
    import av
    parts = []
    try:
        with av.open(str(path)) as container:
            resampler = av.AudioResampler(format="flt", layout="mono", rate=RATE)
            for frame in container.decode(audio=0):
                parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(frame)]
            parts += [f.to_ndarray().reshape(-1) for f in resampler.resample(None)]
    except (av.error.FFmpegError, IndexError, OSError) as error:
        log.warning("Could not read audio: %s", error)
        raise VoiceError("That file couldn't be read as audio. Try a WAV, MP3 or M4A file.") from error
    if not parts:
        raise VoiceError("That file has no sound in it.")
    return np.concatenate(parts).astype("float32")


def write_wav(path, samples):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())


def trim(samples, start, end):
    piece = samples[int(start * RATE):int(end * RATE)]
    seconds = len(piece) / RATE
    if not SHORTEST - 0.05 <= seconds <= LONGEST + 0.05:
        raise VoiceError(f"Choose {SHORTEST:.0f} to {LONGEST:.0f} seconds. This part is {seconds:.1f} seconds.")
    if np.abs(piece).max() < 0.01:
        raise VoiceError("That part is almost silent. Choose another part or record again.")
    return piece


class Voice:
    def __init__(self, folder):
        self.id, self.folder, self.clip = folder.name, folder, folder / "clip.wav"
        data = json.loads((folder / "voice.json").read_text(encoding="utf-8"))
        self.name, self.language = str(data["name"]), data["language"]
        self.words, self.kind = str(data.get("words", "")).strip(), data.get("kind", "recording")
        if self.language not in LANGUAGES or not self.clip.is_file():
            raise ValueError("incomplete voice")

    @property
    def ready(self):
        return bool(self.words)


class Voices:
    def __init__(self, settings, root=None):
        self.settings, self.root = settings, root or paths.VOICES

    def all(self):
        found = []
        for folder in sorted(self.root.glob("*/")) if self.root.is_dir() else []:
            try:
                found.append(Voice(folder))
            except (OSError, ValueError, KeyError) as error:
                log.warning("Skipping voice folder %s: %s", folder.name, error)
        return sorted(found, key=lambda v: v.name.lower())

    def of(self, language):
        return [v for v in self.all() if v.language == language]

    def get(self, voice_id):
        return next((v for v in self.all() if v.id == voice_id), None)

    def save(self, name, language, words, samples=None, kind="recording", voice_id=None):
        """Create a voice, or change one when voice_id is given."""
        name, words = name.strip(), " ".join(words.split())
        if not name:
            raise VoiceError("Enter a name for this voice.")
        if any(v.name.lower() == name.lower() and v.id != voice_id for v in self.of(language)):
            raise VoiceError("You already have a voice with that name. Choose another name.")
        if not words:
            raise VoiceError("Enter the exact words spoken in the recording.")
        if samples is None and not voice_id:
            raise VoiceError("Record, choose or generate a voice first.")
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30]
        voice_id = voice_id or f"{slug or 'voice'}-{uuid.uuid4().hex[:6]}"
        folder = self.root / voice_id
        folder.mkdir(parents=True, exist_ok=True)
        if samples is not None:
            write_wav(folder / "clip.wav", samples)
        (folder / "voice.json").write_text(json.dumps(
            {"name": name, "language": language, "words": words, "kind": kind},
            indent=2, ensure_ascii=False), encoding="utf-8")
        if language not in self.settings["languages"]:
            self.settings["languages"] = self.settings["languages"] + [language]
        if self.get(self.settings["voices"].get(language)) is None:
            self.settings.put("voices", language, voice_id)
        return self.get(voice_id)

    def remove(self, voice_id):
        voice = self.get(voice_id)
        if voice and voice.folder.parent == self.root:
            shutil.rmtree(voice.folder)

    def chosen(self, language, app=None):
        """The voice to use for a language, or None for the stand-in voice."""
        ready = {v.id: v for v in self.all() if v.ready}
        picks = []
        if app and self.settings["voice_per_app"]:
            own = self.settings["app_voices"].get(FAMILY.get(app), {})
            picks += [own.get(language)]
        main = self.settings["voices"]
        picks += [main.get(language)]
        picks += [v.id for v in ready.values() if v.language == language]
        # A voice from another language still sounds like the right person.
        picks += [main.get(other) for other in self.settings["languages"]]
        return next((ready[p] for p in picks if p in ready), None)

    def next(self, language):
        """Switch to the following voice for a language. Returns it."""
        options = [v for v in self.of(language) if v.ready]
        if not options:
            return None
        ids = [v.id for v in options]
        now = self.settings["voices"].get(language)
        voice = options[(ids.index(now) + 1) % len(ids) if now in ids else 0]
        self.settings.put("voices", language, voice.id)
        return voice
