"""Light and dark colors, and small drawn controls."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication

LIGHT = dict(page="#ffffff", side="#f5f6f7", text="#1c1e21", soft="#5b6066", line="#e1e4e8", strong="#c3c8ce",
             button="#ffffff", hover="#eef0f2", accent="#1a66b3", accent_bg="#e4f0fb", card="#f5f6f7",
             good="#2f6b12", good_bg="#e8f3dc", warn="#7a4a06", warn_bg="#fbeed6", bad="#a32d2d")
DARK = dict(page="#1f1f1f", side="#181818", text="#ececec", soft="#a9adb2", line="#333538", strong="#4b4f54",
            button="#2a2b2d", hover="#35373a", accent="#8fc3f5", accent_bg="#17344f", card="#282a2c",
            good="#b2d98a", good_bg="#263a17", warn="#f2c37a", warn_bg="#433011", bad="#f29b9b")
# Windows' own icon font, present in Windows 10 and 11.
ICONS = dict(home="\ue80f", voices="\ue720", reading="\ue736", apps="\ue8bd", keys="\ue765", settings="\ue713",
             play="\ue768", pause="\ue769", skip="\ue893", stop="\ue71a", replay="\ue72c", mute="\ue74f",
             sound="\ue767", add="\ue710", edit="\ue70f", close="\ue711", pin="\ue718", back="\ue72b",
             file="\ue838", language="\ue774", copy="\ue8c8", remove="\ue74d", power="\ue7e8")


def choose(appearance):
    """Use light or dark, also for title bars, or follow Windows."""
    QApplication.styleHints().setColorScheme({"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(
        appearance, Qt.ColorScheme.Unknown))


def dark():
    return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def colors():
    return DARK if dark() else LIGHT


def icon(name, color=None, size=16):
    ratio = 3
    picture = QPixmap(size * ratio, size * ratio)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.TextAntialiasing)
    font = QFont("Segoe MDL2 Assets")
    font.setPixelSize(size * ratio)
    painter.setFont(font)
    painter.setPen(QColor(color or colors()["text"]))
    painter.drawText(picture.rect(), Qt.AlignCenter, ICONS[name])
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return QIcon(picture)


def app_icon(muted=False):
    picture = QPixmap(64, 64)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor("#6b7177" if muted else "#1a66b3"))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(0, 0, 64, 64, 16, 16)
    painter.setPen(QPen(QColor("white"), 5, Qt.SolidLine, Qt.RoundCap))
    for i, height in enumerate((2, 2, 2, 2, 2) if muted else (6, 14, 21, 11, 5)):
        painter.drawLine(12 + i * 10, 32 - height, 12 + i * 10, 32 + height)
    painter.end()
    return QIcon(picture)


def apply(app):
    c = colors()
    palette = QPalette()
    for role, name in ((QPalette.Window, "page"), (QPalette.WindowText, "text"), (QPalette.Base, "page"),
                       (QPalette.AlternateBase, "side"), (QPalette.Text, "text"), (QPalette.Button, "button"),
                       (QPalette.ButtonText, "text"), (QPalette.ToolTipBase, "card"), (QPalette.ToolTipText, "text"),
                       (QPalette.PlaceholderText, "soft"), (QPalette.Highlight, "accent"), (QPalette.Accent, "accent")):
        palette.setColor(role, QColor(c[name]))
    palette.setColor(QPalette.HighlightedText, QColor(c["page"]))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        * {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 10pt; }}
        QToolTip {{ color: {c['text']}; background: {c['card']}; border: 1px solid {c['line']}; }}
        #side {{ background: {c['side']}; border-right: 1px solid {c['line']}; }}
        #side QPushButton {{ text-align: left; border: 0; border-radius: 6px; padding: 9px 12px; background: transparent; }}
        #side QPushButton:hover {{ background: {c['hover']}; }}
        #side QPushButton:checked {{ background: {c['accent_bg']}; color: {c['accent']}; font-weight: 600; }}
        QPushButton {{ background: {c['button']}; border: 1px solid {c['strong']}; border-radius: 6px; padding: 6px 12px; }}
        QPushButton:hover {{ background: {c['hover']}; }}
        QPushButton:focus {{ border: 1px solid {c['accent']}; }}
        QPushButton:checked {{ background: {c['accent_bg']}; color: {c['accent']}; }}
        QPushButton:disabled {{ color: {c['soft']}; border-color: {c['line']}; }}
        QPushButton#main {{ background: {c['text']}; color: {c['page']}; border-color: {c['text']}; }}
        #title {{ font-size: 15pt; font-weight: 600; }}
        #heading {{ font-size: 11pt; font-weight: 600; }}
        #soft {{ color: {c['soft']}; font-size: 9pt; }}
        #bad {{ color: {c['bad']}; }}
        #card {{ background: {c['card']}; border-radius: 8px; }}
        #row {{ border-top: 1px solid {c['line']}; }}
        #warn {{ background: {c['warn_bg']}; color: {c['warn']}; border-radius: 6px; padding: 3px 8px; font-size: 9pt; }}
        QProgressBar {{ background: {c['line']}; border: 0; border-radius: 2px; max-height: 4px; min-height: 4px; }}
        QProgressBar::chunk {{ background: {c['accent']}; border-radius: 2px; }}
        QLineEdit, QPlainTextEdit {{ border: 1px solid {c['strong']}; border-radius: 6px; padding: 5px; background: {c['page']}; }}
        QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {c['accent']}; }}
        QScrollArea {{ border: 0; }}
    """)


class Switch(QAbstractButton):
    """An on/off switch that works with mouse and keyboard."""

    def __init__(self, on=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)

    def sizeHint(self):
        return QSize(40, 22)

    def paintEvent(self, event):
        c, painter = colors(), QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(1, 1, 38, 20)
        painter.setPen(QPen(QColor(c["accent"] if self.isChecked() or self.hasFocus() else c["soft"]), 1.4))
        painter.setBrush(QColor(c["accent"]) if self.isChecked() else Qt.NoBrush)
        painter.drawRoundedRect(box, 10, 10)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(c["page"] if self.isChecked() else c["soft"]))
        painter.drawEllipse(QRectF(23 if self.isChecked() else 5, 5, 12, 12))
