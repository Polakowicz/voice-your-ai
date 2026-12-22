"""Downloads the speech model: one fixed version, checked file by file. Continues where it stopped."""
import hashlib
import sys
import time
import urllib.error
import urllib.request

import paths

SOURCE = "https://huggingface.co/k2-fsa/OmniVoice/resolve/3fc979d1cd72492cd679c5ac2611e0d7ac047ba1/"
FILES = {  # name: (size, SHA-256)
    "README.md": (9424, "b5d645a1874baa96a460a0e3a7d5a262811d682d04ce235878a16d5fed287fd3"),
    "chat_template.jinja": (4168, "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8"),
    "config.json": (2238, "5e359117e13b420c5e0c925d4aba650d624767131f1d1746928f8b850d5dc372"),
    "tokenizer_config.json": (533, "49f78845596a82bf15c83673794bdf9f76f812b11f60ab6a2239d9be65b00676"),
    "tokenizer.json": (11423986, "408f669b7e2b045fdf54201d815bd364e6667dbd845115da81239c40bc6dcfd1"),
    "audio_tokenizer/LICENSE": (9171, "ac933dc084d119bd20401956b90d11ae87c248b2da62622cd580d82cdf2fa049"),
    "audio_tokenizer/README.md": (734, "e812bef85f582c8e6f54364d699ff74f0e9eb137a9e71bf2ebc1525198f09c4f"),
    "audio_tokenizer/config.json": (2531, "eefb20806f7104e77c9a5277c9df0f9bb8826b08eb1d4e8ab2b9829b6ef9fac1"),
    "audio_tokenizer/preprocessor_config.json": (
        206, "ae61eea88558608ee2fa86d2aec9fce8d99a5ff75d09cb7651ccce21ae1d9084"),
    "audio_tokenizer/model.safetensors": (
        805665628, "fe7c5e8785e0a05833e1bfc3e002ec7f55af21e306b2e7154a448c1f54ccfb0d"),
    "model.safetensors": (2450344112, "730839316de585f4c8298ec0e1712efc10fb19c6fa4e36eb741cb8d51ebcf6aa"),
}
BLOCK = 1 << 20
TRIES = 6  # in a row without receiving anything new


class DownloadError(Exception):
    """A problem to show to the person, in plain words."""


def good(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == digest


def fetch(url, part, size, progress):
    """Adds what is missing to the partial file."""
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have == size:
        return
    request = urllib.request.Request(url, headers={"User-Agent": "VoiceYourAI", "Accept-Encoding": "identity",
                                                   **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(request, timeout=30) as answer:
        if have and answer.status != 206:  # the server started again from the beginning
            have = 0
        with open(part, "ab" if have else "wb") as file:
            while have < size and (block := answer.read(min(BLOCK, size - have))):
                file.write(block)
                have += len(block)
                progress(have)


def get(name, size, digest, folder, source, progress, wait):
    path = folder / name
    part = path.with_name(path.name + ".part")
    path.parent.mkdir(parents=True, exist_ok=True)
    failures, damaged = 0, 0
    while True:
        before = part.stat().st_size if part.exists() else 0
        try:
            fetch(source + name, part, size, progress)
            problem = None
        except urllib.error.HTTPError as error:
            problem = f"the server answered {error.code}"
        except OSError as error:  # includes no network, timeouts and a full disk
            if getattr(error, "errno", None) == 28:
                raise DownloadError("The disk is full. Free some space, then run the installer again.") from error
            problem = "the connection was lost"
        except Exception as error:  # a reply cut off in the middle
            problem = type(error).__name__
        after = part.stat().st_size if part.exists() else 0
        if after == size:
            if good(part, size, digest):
                part.replace(path)
                return
            part.unlink()
            damaged += 1
            if damaged == 2:
                raise DownloadError(f"{name} arrived damaged twice, so it was not used. Try again later.")
            continue
        failures = 0 if after > before else failures + 1
        if failures == TRIES:
            raise DownloadError(f"The voice model couldn't be downloaded: {problem or 'the file was incomplete'}. "
                                "Run the installer again to continue where it stopped.")
        wait(min(2 ** failures, 20))


def download(folder=None, source=SOURCE, files=FILES, say=print, wait=time.sleep):
    folder = folder or paths.MODEL
    total, done, shown = sum(size for size, _ in files.values()), 0, [-1]

    def report(have):
        percent = int((done + have) * 100 / total)
        if percent // 5 > shown[0]:
            shown[0] = percent // 5
            say(f"  {percent}% of {total / 1e9:.1f} GB")

    for name, (size, digest) in files.items():
        if not good(folder / name, size, digest):
            get(name, size, digest, folder, source, report, wait)
        done += size
        report(0)


if __name__ == "__main__":
    try:
        download(say=lambda text: print(text, flush=True))
    except DownloadError as error:
        print(error)
        sys.exit(1)
