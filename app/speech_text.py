"""Turn a Markdown reply into short pieces worth reading aloud."""
import re

from languages import LANGUAGES, detect

_FENCE = re.compile(r"^[ \t>]*(`{3,}|~{3,})[^\n]*\n(.*?)(?:^[ \t>]*\1[`~]*[ \t]*$|\Z)", re.M | re.S)
_URL = re.compile(r"(?:https?://|www\.)[^\s<>)\]]+")
_WIN_PATH = re.compile(r"(?<!\w)[A-Za-z]:[\\/][^\s,;)\"'`]*")
_UNIX_PATH = re.compile(r"(?<![\w/])(?:~|\.{1,2})?/(?:[\w.@-]+/)+[\w.@-]*")
_REL_PATH = re.compile(r"(?<![\w/\\])(?:[\w.@-]+[\\/])+[\w@-]+\.\w{1,8}(?::\d+)?(?!\w)")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
_WIDE = re.compile(r"[\u1100-\u11ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_CODE, _TABLE = "\ue000", "\ue001"  # private characters, replaced by spoken words later
_ENDS = ".!?:;…\"'”)。！？।"
MINUTE = 960  # characters spoken in about a minute


def _is_table_line(line):
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2 or bool(
        re.fullmatch(r":?-{2,}:?(\s*\|\s*:?-{2,}:?)+", s))


def _tables(text, mode):
    out, inside = [], False
    for line in text.split("\n"):
        if not _is_table_line(line):
            inside = False
            out.append(line)
            continue
        if not inside:
            out += ["", _TABLE, ""] if mode == "announce" else [""]
        inside = True
        if mode == "read" and not re.fullmatch(r"[\s|:-]+", line):
            out += [", ".join(c.strip() for c in line.strip().strip("|").split("|") if c.strip()), ""]
    return "\n".join(out)


def clean(markdown, code="skip", tables="skip", links="skip"):
    """Return paragraphs of speakable text as (text, is_title)."""
    kept_code = []

    def fence(match):
        if code == "announce":
            return f"\n\n{_CODE}\n\n"
        if code == "read":
            kept_code.append([l.strip() for l in match.group(2).split("\n") if re.search(r"\w", l)])
            return f"\n\n{_CODE}{len(kept_code) - 1}\n\n"
        return "\n\n"

    def inline_code(match):
        inner = match.group(2).strip()
        # Short plain names are part of the sentence; anything code-like is noise.
        plain = len(inner) <= 40 and re.fullmatch(r"[\w .+-]+", inner)
        return inner if plain or code == "read" else ""

    text = re.sub(f"[{_CODE}{_TABLE}]", "", markdown.replace("\r\n", "\n"))
    text = _FENCE.sub(fence, text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = _tables(text, tables)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\((?:[^()]|\([^()]*\))*\)", r"\1", text)
    text = re.sub(r"(`+)(.+?)\1", inline_code, text)
    text = re.sub(r"</?[A-Za-z][^>\n]*>", "", text)
    if links == "skip":
        for pattern in (_URL, _WIN_PATH, _UNIX_PATH, _REL_PATH):
            text = pattern.sub("", text)
    text = _EMOJI.sub("", text)

    paragraphs, current = [], []

    def flush(title=False):
        if current:
            paragraphs.append((" ".join(current), title))
            current.clear()

    for line in text.split("\n"):
        line = re.sub(r"^\s*(?:>\s?)+", "", line).strip()
        if not line or re.fullmatch(r"([-*_=]\s*){3,}", line):
            flush()
            continue
        block = re.match(r"(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)", line)
        if block:
            flush()
            line = re.sub(r"^\[[ xX]\]\s*", "", line[block.end():])
        current.append(line)
        if block and block.group().startswith("#"):
            flush(title=True)
    flush()

    result = []
    for p, title in paragraphs:
        if p.startswith(_CODE) and p[1:].isdigit():
            result += [(l if l[-1] in _ENDS else l + ".", False) for l in kept_code[int(p[1:])]]
            continue
        if p in (_CODE, _TABLE):
            result.append((p, False))
            continue
        p = re.sub(r"(\*\*|__|~~)(.+?)\1", r"\2", p)
        p = re.sub(r"(?<!\w)([*_])(\S(?:.*?\S)?)\1(?!\w)", r"\2", p)
        p = re.sub(r"\(\s*[,;:]?\s*\)|\[\s*\]", "", p)
        p = p.replace("→", ", ").replace("·", ", ")
        p = re.sub(r"\s+([,.;:!?])", r"\1", p)
        p = re.sub(r"\s+", " ", p).strip(" -*|")
        if not re.search(r"\w", p):
            continue
        if p[-1] not in _ENDS:
            p += "。" if _WIDE.search(p[-1]) else "."
        result.append((p, title))
    return result


def cost(text):
    """Length in Latin-letter terms; Chinese, Japanese and Korean say more per character."""
    return len(text) + 2 * len(_WIDE.findall(text))


def _split_long(sentence, limit):
    while cost(sentence) > limit:
        room = limit // 3 if _WIDE.search(sentence[:limit]) else limit
        cut = max(sentence.rfind(mark, 0, room) + len(mark) - 1
                  for mark in (", ", "; ", ": ", " – ", " — ", "，", "、", "；"))
        if cut < room // 3:
            cut = sentence.rfind(" ", 0, room)
        if cut <= 0:
            cut = room - 1
        yield sentence[:cut + 1].strip()
        sentence = sentence[cut + 1:].strip()
    if sentence:
        yield sentence


def _sentences(paragraph):
    start = 0
    for match in re.finditer(r"(?<=[.!?…।])\s+|(?<=[。！？])\s*", paragraph):
        following = re.search(r"\w", paragraph[match.end():])
        if not following or following.group().islower():
            continue  # "e.g. this" is not a new sentence
        if paragraph[start:match.start()].strip():
            yield paragraph[start:match.start()].strip()
        start = match.end()
    if paragraph[start:].strip():
        yield paragraph[start:].strip()


def _shorten(paragraphs):
    """Keep titles up to the first real paragraph, and that paragraph."""
    for i, (_, title) in enumerate(paragraphs):
        if not title:
            return paragraphs[:i + 1]
    return paragraphs


def chunks(markdown, languages=("en",), code="skip", tables="skip", links="skip", length="full",
           limit=280, first_limit=140):
    """List of (language, text) pieces. The first is short so sound starts soon."""
    paragraphs = clean(markdown, code, tables, links)
    if length == "paragraph":
        paragraphs = _shorten(paragraphs)
    main = detect(" ".join(p for p, _ in paragraphs if p not in (_CODE, _TABLE)), languages)
    out, used = [], 0
    for paragraph, _ in paragraphs:
        if paragraph in (_CODE, _TABLE):
            says = LANGUAGES[main]
            out.append((main, says.code_block if paragraph == _CODE else says.table))
            continue
        lang = detect(paragraph, languages, main)
        buffer = ""
        for sentence in _sentences(paragraph):
            for part in _split_long(sentence, limit):
                cap = limit if out else first_limit
                if buffer and cost(buffer) + cost(part) + 1 > cap:
                    out.append((lang, buffer))
                    buffer = part
                else:
                    buffer = f"{buffer} {part}".strip()
        if buffer:
            out.append((lang, buffer))
    if length == "minute":
        for i, (_, piece) in enumerate(out):
            used += cost(piece)
            if used > MINUTE and i:
                return out[:i]
    return out
