"""Where things live. Personal files stay in data/, so updates never touch them."""
import os
from pathlib import Path

APP = Path(__file__).resolve().parent
HOME = APP.parent
DATA = Path(os.environ.get("VOICEYOURAI_DATA") or HOME / "data")
MODEL = Path(os.environ.get("VOICEYOURAI_MODEL") or HOME / "models" / "OmniVoice")
SETTINGS = DATA / "settings.json"
TOKEN = DATA / "token"
VOICES = DATA / "voices"
CACHE = DATA / "cache"
LOGS = DATA / "logs"
