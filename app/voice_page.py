"""The page for adding or changing a voice: record, choose a file or generate, then trim."""
import threading

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

import theme
from engine_client import EngineError
from languages import LANGUAGES
from voices import LONGEST, RATE, SHORTEST, VoiceError, read_audio, trim

SOUNDS = "Audio (*.wav *.mp3 *.m4a *.flac *.ogg *.opus *.aac *.webm *.mp4)"


class Recorder:
    """Collects sound from the default microphone."""
    LIMIT = 60

    def __init__(self):
        self.stream, self.parts = None, []

    def start(self):
        import sounddevice as sd
        self.parts = []
        self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32",
                                     callback=lambda data, *_: self.parts.append(data[:, 0].copy()))
        self.stream.start()

    @property
    def seconds(self):
        return sum(map(len, list(self.parts))) / RATE

    def stop(self):
        stream, self.stream = self.stream, None
        if stream:
            stream.stop()
            stream.close()
        return np.concatenate(self.parts) if self.parts else np.zeros(0, "float32")


class Trimmer(QWidget):
    """The sound as a wave, with two edges to drag."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(84)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip("Drag either edge, or drag the middle to move the selection")
        self.samples, self.start, self.end, self.grip = None, 0.0, 0.0, None

    @property
    def seconds(self):
        return 0 if self.samples is None else len(self.samples) / RATE

    def set(self, samples):
        self.samples = samples
        self.start, self.end = 0.0, min(self.seconds, LONGEST)
        self.changed.emit()
        self.update()

    def _x(self, second):
        return second / self.seconds * (self.width() - 1)

    def paintEvent(self, event):
        c, p = theme.colors(), QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(self.rect(), 8, 8)
        if not self.seconds:
            return
        left, right, middle = self._x(self.start), self._x(self.end), self.height() / 2
        p.setBrush(QColor(c["accent_bg"]))
        p.drawRect(QRectF(left, 0, right - left, self.height()))
        bars = max(self.width() // 4, 1)
        loud = max(np.abs(self.samples).max(), 0.01)
        for i, part in enumerate(np.array_split(self.samples, bars)):
            x = i * self.width() / bars + 2
            height = max(1, float(np.abs(part).max() / loud) * (middle - 8)) if len(part) else 1
            p.setPen(QPen(QColor(c["accent"] if left <= x <= right else c["strong"]), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, middle - height), QPointF(x, middle + height))
        p.setPen(QPen(QColor(c["accent"]), 3))
        for x in (max(left, 1.5), min(right, self.width() - 1.5)):
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))

    def mousePressEvent(self, event):
        if not self.seconds:
            return
        x = event.position().x()
        near_start, near_end = abs(x - self._x(self.start)), abs(x - self._x(self.end))
        self.grip = "start" if near_start < 10 and near_start <= near_end else "end" if near_end < 10 else "all"
        self._from = (x, self.start, self.end)

    def mouseMoveEvent(self, event):
        if not self.grip:
            return
        x, start, end = self._from
        self.move(self.grip, start, end, (event.position().x() - x) / self.width() * self.seconds)

    def move(self, grip, start, end, by):
        if grip == "start":
            self.start = min(max(0, start + by, self.end - LONGEST), max(0, self.end - SHORTEST))
        elif grip == "end":
            self.end = max(min(self.seconds, end + by, self.start + LONGEST), min(self.seconds, self.start + SHORTEST))
        else:
            by = min(max(by, -start), self.seconds - end)
            self.start, self.end = start + by, end + by
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, event):
        self.grip = None

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -0.1, Qt.Key_Right: 0.1}.get(event.key())
        if step is None or not self.seconds:
            return super().keyPressEvent(event)
        grip = "end" if event.modifiers() & Qt.ShiftModifier else "start" if event.modifiers() & Qt.ControlModifier else "all"
        self.move(grip, self.start, self.end, step)


class VoicePage(QWidget):
    closed = Signal()
    generated = Signal(object, str, str, int)

    def __init__(self, voices, engine, player):
        super().__init__()
        self.voices, self.engine, self.player = voices, engine, player
        self.recorder, self.voice, self.kind, self.request = Recorder(), None, "recording", 0
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 20)
        box.setSpacing(8)
        self.title = QLabel(objectName="title")
        box.addWidget(self.title)
        self.language, self.name = QComboBox(), QLineEdit(maxLength=40, placeholderText="My voice")
        for code, language in LANGUAGES.items():
            self.language.addItem(language.name, code)
        fields = QHBoxLayout()
        for text, widget in (("Language", self.language), ("Name", self.name)):
            column = QVBoxLayout()
            label = QLabel(text, buddy=widget)
            column.addWidget(label)
            widget.setMinimumHeight(34)
            column.addWidget(widget)
            column.addStretch()
            fields.addLayout(column, 1)
        box.addLayout(fields)

        box.addSpacing(6)
        box.addWidget(QLabel("Record or choose 3 to 10 seconds of clear speech, without music"))
        sources = QHBoxLayout()
        self.record = QPushButton("Record")
        self.choose = QPushButton("Choose file")
        self.listen = QPushButton("Listen")
        for button in (self.record, self.choose, self.listen):
            sources.addWidget(button)
        sources.addStretch()
        self.length = QLabel(objectName="soft")
        sources.addWidget(self.length)
        box.addLayout(sources)
        self.trimmer = Trimmer()
        box.addWidget(self.trimmer)

        make = QHBoxLayout()
        make.addWidget(QLabel("No recording?"))
        self.gender, self.pitch = QComboBox(), QComboBox()
        for text, value in (("Female", "female"), ("Male", "male")):
            self.gender.addItem(text, value)
        for text, value in (("Medium pitch", "moderate pitch"), ("Low pitch", "low pitch"), ("High pitch", "high pitch")):
            self.pitch.addItem(text, value)
        self.make = QPushButton("Generate voice")
        for widget in (self.gender, self.pitch, self.make):
            make.addWidget(widget)
        make.addStretch()
        box.addLayout(make)

        box.addSpacing(6)
        self.words = QPlainTextEdit(tabChangesFocus=True)
        self.words.setFixedHeight(64)
        box.addWidget(QLabel("Exact words in the selected part", buddy=self.words))
        box.addWidget(self.words)
        self.agree = QCheckBox("This is my voice, or I have permission to use it")
        box.addWidget(self.agree)
        self.problem = QLabel(objectName="bad", wordWrap=True)
        self.problem.setMinimumHeight(20)
        box.addWidget(self.problem)
        buttons = QHBoxLayout()
        self.save = QPushButton("Save voice", objectName="main")
        cancel = QPushButton("Cancel")
        self.delete = QPushButton("Remove voice")
        buttons.addWidget(self.save)
        buttons.addWidget(cancel)
        buttons.addStretch()
        buttons.addWidget(self.delete)
        box.addLayout(buttons)
        box.addStretch()

        self.record.clicked.connect(self._record)
        self.choose.clicked.connect(self._choose)
        self.listen.clicked.connect(self._listen)
        self.make.clicked.connect(self._generate)
        self.save.clicked.connect(self._save)
        self.delete.clicked.connect(self._remove)
        cancel.clicked.connect(self.leave)
        self.trimmer.changed.connect(self._show_length)
        self.generated.connect(self._made)
        self.name.textEdited.connect(lambda: self.problem.clear())
        self.words.textChanged.connect(lambda: self.problem.clear())
        self.agree.toggled.connect(lambda: self.problem.clear())
        self.clock = QTimer(self, interval=100)
        self.clock.timeout.connect(self._recording)
        self.sample, self.touched = None, False

    def open(self, voice=None, language=None):
        self.voice, self.kind, self.touched = voice, voice.kind if voice else "recording", False
        self.request += 1
        self.title.setText("Edit voice" if voice else "Add voice")
        self.language.setCurrentIndex(self.language.findData(voice.language if voice else language or "en"))
        self.language.setEnabled(voice is None)
        self.name.setText(voice.name if voice else "")
        self.words.setPlainText(voice.words if voice else "")
        self.agree.setChecked(voice is not None)
        self.delete.setVisible(voice is not None)
        self.make.setEnabled(True)
        self.make.setText("Generate voice")
        try:
            self.trimmer.set(read_audio(voice.clip) if voice else None)
            self.problem.clear()
        except VoiceError as error:
            self.trimmer.set(None)
            self.problem.setText(str(error))
        self._sync()

    def leave(self):
        self.request += 1  # ignores a voice that is still being generated
        if self.recorder.stream:
            self._stop_recording()
        self.closed.emit()

    def _sync(self):
        self.listen.setEnabled(self.trimmer.seconds > 0)
        self.agree.setVisible(self.kind == "recording")

    def _show_length(self):
        t = self.trimmer
        self.length.setText(f"{t.end - t.start:.1f} s selected of {t.seconds:.1f} s" if t.seconds else "")
        self.touched = True

    def _take(self, samples, kind="recording"):
        self.kind = kind
        if kind == "recording":
            self.agree.setChecked(False)
        self.trimmer.set(samples)
        self.problem.clear()
        self._sync()

    def _record(self):
        if self.recorder.stream:
            return self._stop_recording()
        try:
            self.player.hold(True)
            self.recorder.start()
        except Exception:
            self.player.hold(False)
            self.problem.setText("The microphone couldn't be used. Check that one is connected and that Windows "
                                 "allows desktop apps to use it (Settings, Privacy, Microphone).")
            return
        self.problem.clear()
        self.record.setText("Stop recording")
        self.clock.start()

    def _recording(self):
        self.length.setText(f"Recording, {self.recorder.seconds:.1f} s")
        if self.recorder.seconds >= Recorder.LIMIT:
            self._stop_recording()

    def _stop_recording(self):
        self.clock.stop()
        self.record.setText("Record again")
        samples = self.recorder.stop()
        self.player.hold(False)
        if len(samples):
            self._take(samples)

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a recording", "", SOUNDS)
        if path:
            self.load(path)

    def load(self, path):
        try:
            self._take(read_audio(path))
        except VoiceError as error:
            self.problem.setText(str(error))

    def _part(self):
        if self.trimmer.samples is None:
            raise VoiceError("Record, choose or generate a voice first.")
        return trim(self.trimmer.samples, self.trimmer.start, self.trimmer.end)

    def _listen(self):
        try:
            if self.player.muted:
                raise VoiceError("Sound is muted. Unmute it on the Home page to listen.")
            self.player.play_sound((np.clip(self._part(), -1, 1) * 32767).astype("int16"), "Recording")
        except VoiceError as error:
            self.problem.setText(str(error))

    def _generate(self):
        self.request += 1
        language, number = self.language.currentData(), self.request
        text = LANGUAGES[language].sample
        look = f"{self.gender.currentData()}, {self.pitch.currentData()}"
        self.make.setEnabled(False)
        self.make.setText("Generating…")

        def work():
            try:
                self.generated.emit(self.engine.design(look, text, language) / 32768, text, "", number)
            except EngineError as error:
                self.generated.emit(None, text, str(error), number)

        threading.Thread(target=work, daemon=True).start()

    def _made(self, samples, text, error, number):
        if number != self.request:
            return
        self.make.setEnabled(True)
        self.make.setText("Generate again")
        if samples is None:
            self.problem.setText(f"The voice couldn't be generated. {error}")
            return
        self._take(samples.astype("float32"), "generated")
        self.words.setPlainText(text)
        if not self.name.text().strip():
            self.name.setText(f"{self.gender.currentText()}, {self.pitch.currentText().lower()}")
        if not self.player.muted:
            self._listen()

    def _save(self):
        try:
            if self.kind == "recording" and not self.agree.isChecked():
                raise VoiceError("Confirm that you may use this voice.")
            samples = self._part() if self.touched or not self.voice else None
            self.voices.save(self.name.text(), self.language.currentData(), self.words.toPlainText(), samples,
                             self.kind, self.voice and self.voice.id)
        except VoiceError as error:
            return self.problem.setText(str(error))
        self.closed.emit()

    def _remove(self):
        if QMessageBox.question(self, "Remove voice", f"Remove “{self.voice.name}”? Its recording will be deleted.",
                                QMessageBox.Yes | QMessageBox.Cancel) == QMessageBox.Yes:
            self.voices.remove(self.voice.id)
            self.closed.emit()
