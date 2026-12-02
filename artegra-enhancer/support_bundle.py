"""Write an explicitly requested, redacted diagnostic bundle. Never uploads."""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform
import re
import secrets
import zipfile

PRIVATE_KEY = re.compile(r"token|password|secret|authorization|cookie|api.?key|(?:^|_)(?:user|email|hostname|computer|path|dir|filename|name)(?:$|_)", re.I)
URL = re.compile(r"(?:https?|file)://[^\s\"<>]+", re.I)
DRIVE = re.compile(r"(?<!\w)[a-z]:[\\/][^\r\n\"<>]*", re.I)
UNC = re.compile(r"\\\\[^\r\n\"<>]+")
POSIX = re.compile(r"(?<![\w:])/(?!/)[^\s\"<>]+")
BEARER = re.compile(r"\bBearer\s+[^\s\"<>,;]+", re.I)
SECRET_ASSIGNMENT = re.compile(r"(?i)(?:api[_-]?key|access[_-]?token|token|password|secret|cookie)\s*[\"']?\s*[:=]\s*[\"']?[^\s\"',;}]+")
TOKEN = re.compile(r"\b(?:gh[pousr]_|github_pat_|hf_)[A-Za-z0-9_]+")
ADDRESS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")

# File names. A Windows file name may hold any character except these and control characters, so a name in a
# log line runs back from its extension to one of them, or to the start of the text. Words before the name in the
# same sentence go with it ("Saved Smith (final).png" becomes "<redacted>"): the row's event still says what happened.
NAME_STOP = frozenset('<>:"/\\|?*') | frozenset(map(chr, range(32)))
NAME_MAX = 255                               # the longest name Windows allows, so no name starts further back
# The types a person's file can have in the logs: the images the app reads and writes, what people try to add
# (design, render and camera files), the .json recipe file beside each result, and the dot-named work copies of
# both (".<name>_cu2x.<hex>.partial.png", ".<name>_cu2x.json.<hex>.tmp").
# An extension followed by "(" is code in a traceback ("response.json()"), not a name.
FILE_TYPE = r"\.(?:png|jpe?g|jpe|jfif|tiff?|webp|bmp|dib|gif|exr|hdr|psd|psb|tga|dds|heic|heif|avif|jxl|dng|vrimg|json)"
FILE_EXTENSION = re.compile(FILE_TYPE + r"(?:\.[\w-]+)*(?![\w(-])", re.I)
# A type on its own, with nothing after it that could be a name (".png", not ".png.Smith").
BARE_TYPE = re.compile(FILE_TYPE, re.I)
# The app's own file names, which say nothing about a person's work and help support read a log.
APP_FILE = re.compile(
    r"(?:config|service|folders|settings(?:-meta|-extra)?|media|paused|notifications|local-table|host|environment"
    r"|engine-started|checkpoint|card_factors|runtime-receipt|models\.manifest|model-licence-acceptance"
    r"|installation(?:-location|-consent)?|source-manifest|MANIFEST(?:-banded)?|\.artegra-runtime|stage\d+\.graph"
    r"|[a-z]{0,2}[0-9a-f]{6,64})\.json(?:\.[\w-]+)*", re.I)
APP_TOKEN = re.compile(r"[\w.-]*\Z")
# Every log line the service echoes to host-service.log starts "12:34:56.789 LEVEL event job=… item=… stage=…"
# (service/logs.py _echo); only the message after it can hold a name.
ECHO = re.compile(r"([0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3} [A-Z]+ +[\w.-]+(?: (?:job|item|stage)=\S+)* ?)(.*)\Z", re.S)


def redact_file_names(text: str) -> str:
    """Replace every file name in `text` that ends in one of FILE_EXTENSION's types with <redacted>, whatever
    characters it holds. The app's own files stay, and so does a type on its own: one with nothing but spaces before
    it back to the start of the text, a character no file name holds or another such type ("Types: .png, .tif").

    A type after a word and spaces is a name: Windows keeps the space in "Smith House .png". So a
    sentence such as "Choose .png or .tif" loses its words too, since no rule can tell it from a file of that name."""
    out, last, bare_end = [], 0, -1
    for match in FILE_EXTENSION.finditer(text):
        dot = match.start()
        if dot < last:
            continue
        floor = max(last, dot - NAME_MAX)
        space = dot                                               # back over the spaces just before the type
        while space > floor and text[space - 1].isspace() and text[space - 1] not in NAME_STOP:
            space -= 1
        if BARE_TYPE.fullmatch(match.group()) and (
                space == floor or text[space - 1] in NAME_STOP or space - (text[space - 1] == ",") == bare_end):
            bare_end = match.end()
            continue                                              # a type on its own, not a name
        token = APP_TOKEN.search(text, floor, dot).group()
        if APP_FILE.fullmatch(token + match.group()):
            continue
        begin = dot
        while begin > floor and text[begin - 1] not in NAME_STOP:
            begin -= 1
        while text[begin].isspace():
            begin += 1
        out += [text[last:begin], "<redacted>"]
        last = match.end()
    return "".join(out) + text[last:]


def _name_of(value: str):
    """The file name at the end of a full path, or of a bare name with an extension, when the scrub of a line would
    not remove it whole, else None: a dropped .pdf or .max, or a name another pass cuts first ("Quoll 10.0.0.1 .png"
    becomes "Quoll <redacted> .png", and the rest no longer looks like a name)."""
    value = value.strip()
    name = PureWindowsPath(value).name if ("\\" in value or ":" in value) else PurePosixPath(value).name
    if len(name) < 3 or "." not in name.strip(".") or APP_FILE.fullmatch(name):
        return None
    if _scrub(name) == "<redacted>":
        return None
    return name


def known_names(value, key="", found=None):
    """File names the log rows themselves name: the end of every full path, and every value of a name key. A name
    of any other type (a dropped .pdf, a 3ds Max scene) is then redacted wherever a line says it."""
    found = set() if found is None else found
    if isinstance(value, dict):
        for k, v in value.items():
            known_names(v, str(k), found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            known_names(item, key, found)
    elif isinstance(value, str):
        is_path = bool(DRIVE.fullmatch(value) or UNC.fullmatch(value) or (value.startswith("/") and POSIX.fullmatch(value)))
        if is_path or re.search(r"(?:^|_)(?:file)?name(?:$|_)", key, re.I):
            name = _name_of(value)
            if name:
                found.add(name)
    return found


NAME_START = NAME_STOP | frozenset(" \t([',")


class KnownNames:
    """Redacts the known names wherever a text says one, as a whole name (never inside a longer one). It looks only
    where a known name's extension ends, so thousands of names cost little (the save runs while the window waits)."""

    def __init__(self, names):
        self.names = frozenset(names)
        self.longest = max(map(len, self.names))
        suffixes = sorted({name.rsplit(".", 1)[1] for name in self.names}, key=len, reverse=True)
        self.ends = re.compile(r"\.(?:" + "|".join(map(re.escape, suffixes)) + r")(?![\w-]|\.\w)")

    def sub(self, replacement, text):
        out, last = [], 0
        for match in self.ends.finditer(text):
            end = match.end()
            for start in range(max(last, end - self.longest), match.start()):     # the longest name first
                if (start == 0 or text[start - 1] in NAME_START) and text[start:end] in self.names:
                    out += [text[last:start], replacement]
                    last = end
                    break
        return "".join(out) + text[last:]


def names_pattern(names):
    return KnownNames(names) if names else None


def _scrub(text: str, names=None) -> str:
    if names is not None:
        text = names.sub("<redacted>", text)
    for pattern in (SECRET_ASSIGNMENT, BEARER, URL, DRIVE, UNC, POSIX, TOKEN, ADDRESS):
        text = pattern.sub("<redacted>", text)
    return redact_file_names(text)


def sanitize(value, key="", names=None):
    """Redact one value of a log row or setting. `names` is names_pattern() of the names the bundle's rows name."""
    if PRIVATE_KEY.search(key):
        return "<redacted>"
    if isinstance(value, dict):
        return {str(k): sanitize(v, str(k), names) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(item, names=names) for item in value]
    if isinstance(value, str):
        return _scrub(value, names)
    return value


def sanitize_line(line: str, names=None) -> str:
    """A plain log line. An echoed service line keeps its time, level, event and ids; its message is scrubbed."""
    echo = ECHO.match(line)
    if echo:
        return echo.group(1) + _scrub(echo.group(2), names)
    return _scrub(line, names)


def _read_tail(path: Path) -> str:
    with path.open("rb") as stream:
        size = path.stat().st_size
        offset = max(0, size - 256 * 1024)
        stream.seek(offset)
        raw = stream.read(256 * 1024).decode("utf-8", errors="replace")
    return raw.partition("\n")[2] if offset else raw


def _rows(raw: str):
    for row in raw.splitlines():
        try:
            yield row, json.loads(row)
        except (ValueError, TypeError):
            yield row, None


def create_bundle(state_dir: Path, destination: Path, *, limit_bytes=8 * 1024 * 1024) -> dict:
    """Select only application logs/config; omit images, tokens and arbitrary files.

    The ZIP is written beside `destination` under a temporary name and then moved over it, so a save the person
    confirmed (the save dialog asks before it replaces a file) gives the new ZIP, and a save that fails leaves an
    earlier file as it was."""
    state = Path(state_dir).resolve()
    destination = Path(destination)
    candidates = [state / name for name in ("host.log", "host-service.log", "config.json")]
    candidates += sorted((state / "logs").glob("app-*.jsonl"), reverse=True)[:14]
    candidates += sorted((state / "workers").glob("*/comfy-*.log"), reverse=True)[:8]
    texts = []
    for path in candidates:
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(state):
            continue
        texts.append((path, _read_tail(path)))
    # first the names every row names, so the same name is redacted in every file (the service's echo lines in
    # host-service.log carry no data of their own)
    found = set()
    for path, raw in texts:
        if path.suffix == ".json":
            continue
        for _, data in _rows(raw):
            if data is not None:
                known_names(data, found=found)
    names = names_pattern(found)
    selected, total = [], 0
    for path, raw in texts:
        rows = []
        if path.suffix == ".json":
            try:
                raw = json.dumps(sanitize(json.loads(raw), names=names))
            except ValueError:
                raw = "Unreadable configuration omitted."
        for row, data in _rows(raw):
            if data is not None:
                rows.append(json.dumps(sanitize(data, names=names), ensure_ascii=False))
            else:
                rows.append(sanitize_line(row, names))
        content = ("\n".join(rows) + "\n").encode()
        if total + len(content) > limit_bytes:
            break
        # Numbering avoids exposing user-created directory or file names.
        selected.append((f"logs/{len(selected) + 1:02d}.txt", content))
        total += len(content)
    result = {"files": len(selected), "bytes": total, "uploaded": False,
              "platform": platform.system(), "python": platform.python_version()}
    partial = destination.with_name(f".{destination.name}.{secrets.token_hex(4)}.partial")
    try:
        with partial.open("xb") as stream:
            with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, content in selected:
                    archive.writestr(name, content)
                archive.writestr("summary.json", json.dumps(result, indent=2))
        os.replace(partial, destination)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return result
