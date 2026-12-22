"""Steps for install.ps1 and uninstall.ps1 that need Python. Run with one step name."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import autostart
import paths
from sources import claude_code


def start_menu():
    return Path(autostart._shell().SpecialFolders("Programs")) / autostart.NAME


def check(play):
    """Loads the engine and speaks one sentence, as the app does."""
    from engine_client import Engine, EngineError
    from settings import Settings
    from voices import Voices
    settings = Settings()
    engine = Engine(Voices(settings), settings)
    try:
        samples = engine.speak("VoiceYourAI is installed and ready.", "en")
        memory = engine.memory
    except EngineError as error:
        print(f"  The voice engine didn't start: {error}")
        for line in list(engine._errors)[-6:]:
            print(f"    {line}")
        return 1
    finally:
        engine.unload()
    print(f"  Works on {memory['card']}, {memory['total'] / 2**30:.0f} GB")
    if memory["total"] < 5.4 * 2**30:
        print("  This card has less than 6 GB, so generating new voices may fail.")
    if play:
        try:
            import sounddevice
            sounddevice.play(samples, engine.rate, blocking=True)
        except Exception as error:
            print(f"  The sentence couldn't be played: {error}")
    return 0


def shortcuts():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    import theme
    qt = QGuiApplication([])
    theme.app_icon().pixmap(256, 256).save(str(autostart.ICON), "ICO")
    del qt
    autostart.write_shortcut(paths.HOME / autostart.NAME)
    autostart.write_shortcut(start_menu())


def remove():
    """Undoes the changes made outside the app's own folder."""
    problem = 0
    try:
        claude_code.disconnect()
    except claude_code.ConnectError as error:
        print(f"  {error}")
        problem = 1
    for link in (start_menu(), autostart.shortcut()):
        if link.exists() and autostart.target_is_here(link):
            link.unlink()
    return problem


def main(step):
    if step == "check":
        return check("--silent" not in sys.argv)
    if step == "shortcuts":
        return shortcuts()
    if step == "connected":  # 0 yes, 3 no, 4 Claude Code was never used here
        if claude_code.connected():
            return 0
        return 3 if claude_code.settings_file().parent.is_dir() else 4
    if step == "connect":
        try:
            return claude_code.connect()
        except claude_code.ConnectError as error:
            print(f"  {error}")
            return 1
    if step == "autostart":
        return autostart.enable(True)
    if step == "remove":
        return remove()
    print("Unknown step")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
