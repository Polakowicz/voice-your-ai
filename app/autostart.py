"""Start at sign-in, through a shortcut in the person's Startup folder."""
import sys
from pathlib import Path

import paths

NAME = "VoiceYourAI.lnk"
ICON = paths.HOME / "VoiceYourAI.ico"


def _shell():
    import comtypes.client
    return comtypes.client.CreateObject("WScript.Shell", dynamic=True)


def shortcut():
    return Path(_shell().SpecialFolders("Startup")) / NAME


def _link():
    """The Unicode shortcut interface. WScript.Shell fails on folders such as "Żaneta"."""
    import comtypes.client
    import comtypes.persist
    import comtypes.shelllink
    link = comtypes.client.CreateObject(comtypes.shelllink.ShellLink, interface=comtypes.shelllink.IShellLinkW)
    return link, link.QueryInterface(comtypes.persist.IPersistFile)


def write_shortcut(path, arguments=""):
    link, file = _link()
    link.SetPath(str(Path(sys.executable).with_name("pythonw.exe")))
    link.SetArguments(f'"{paths.APP / "main.py"}" {arguments}'.strip())
    link.SetWorkingDirectory(str(paths.HOME))
    link.SetDescription("Reads replies from Claude and ChatGPT aloud")
    if ICON.is_file():
        link.SetIconLocation(str(ICON), 0)
    file.Save(str(path), True)


def target_is_here(path):
    """False when another copy of the app made this shortcut."""
    link, file = _link()
    file.Load(str(path), 0)
    return str(paths.APP / "main.py").lower() in link.GetArguments().lower()


def enabled():
    return shortcut().exists()


def enable(on):
    if on:
        write_shortcut(shortcut(), "--hidden")
    else:
        shortcut().unlink(missing_ok=True)
