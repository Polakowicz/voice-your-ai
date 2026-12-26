"""The installed version, and the script that updates it."""
import os
import re
import subprocess

import paths


def version():
    """The installed version, "unfinished" after an interrupted update, or None when run from the source code."""
    if (paths.HOME / ".git").exists() or not (paths.HOME / "update.cmd").is_file():
        return None
    try:
        text = (paths.HOME / "voiceyourai.installed").read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return None
    return text if re.fullmatch(r"[0-9.]+", text) else "unfinished"


def start():
    """Explorer opens the script, so it goes on when the update closes this app."""
    subprocess.Popen([os.path.join(os.environ["SystemRoot"], "explorer.exe"), str(paths.HOME / "update.cmd")])
