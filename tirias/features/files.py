"""Find and open your documents by name. Only inside your home folder, only common document types."""

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from tirias.features.base import NO_ARGS, PLAIN_TEXT, Feature, FeatureSkill

ALLOWED = frozenset(
    ".pdf .txt .md .doc .docx .odt .rtf .xls .xlsx .ods .csv .ppt .pptx .odp "
    ".png .jpg .jpeg .gif .webp .mp3 .wav .ogg .flac .mp4 .mkv .webm .avi .mov".split())
SKIP_DIRS = frozenset({"node_modules", "__pycache__", "site-packages", "venv", "snap", "models"})
STOP = frozenset({"the", "a", "an", "my", "of", "please", "called", "named", "file", "document", "doc"})


def _tokens(text):
    return [t for t in re.findall(r"[a-z0-9]+", str(text).lower()) if t not in STOP]


def search_files(root, query, limit=5, max_depth=5, max_scanned=40000, seconds=3.0, clock=time.monotonic):
    """Best matching document paths under root. Never follows links, hidden folders or program folders."""
    wanted = _tokens(query)
    if not wanted:
        return []
    root = os.path.realpath(str(root))
    started, scanned, hits = clock(), 0, []
    for folder, dirs, names in os.walk(root, followlinks=False):
        depth = folder[len(root):].count(os.sep)
        dirs[:] = [] if depth >= max_depth else [
            d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
        for name in names:
            scanned += 1
            stem, ext = os.path.splitext(name)
            if name.startswith(".") or ext.lower() not in ALLOWED:
                continue
            have = re.findall(r"[a-z0-9]+", stem.lower())
            joined = " ".join(have)
            if not all(token in joined for token in wanted):
                continue
            full = os.path.join(folder, name)
            if os.path.islink(full):
                continue
            try:
                modified = os.stat(full).st_mtime
            except OSError:
                continue
            hits.append((sum(1 for token in wanted if token in have), modified, full))
        if scanned >= max_scanned or clock() - started > seconds:
            break
    hits.sort(reverse=True)
    return [path for _exact, _modified, path in hits[:limit]]


def _open_default(path):
    exe = shutil.which("xdg-open")
    if exe is None:
        raise OSError("xdg-open is not installed.")
    subprocess.Popen([exe, str(path)], shell=False, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


_QUERY = {
    "type": "object",
    "properties": {"query": {"type": "string", "minLength": 1, "maxLength": 80, "pattern": PLAIN_TEXT}},
    "required": ["query"],
    "additionalProperties": False,
}


class FileSkill(FeatureSkill):
    SKILL_ID = "file_access"
    NAME = "File Finder"
    DESCRIPTION = "Find and open documents by name inside your home folder."
    PERMISSION = "files.read"
    SCHEMAS = {"find_files": _QUERY, "open_file": _QUERY, "recent_downloads": NO_ARGS}
    PRIVATE = ("find_files", "open_file")

    def __init__(self, root, downloads, opener=None, searcher=None):
        super().__init__()
        self._root = Path(root)
        self._downloads = Path(downloads)
        self._opener = opener
        self._search = searcher or search_files

    def _do_find_files(self, query):
        found = self._search(self._root, query)
        if not found:
            return f"I couldn't find a file matching {query}."
        names = [Path(path).name for path in found]
        if len(names) == 1:
            return f"I found {names[0]}."
        return f"I found {len(names)} files: " + ", ".join(names[:-1]) + f" and {names[-1]}."

    def _do_open_file(self, query):
        found = self._search(self._root, query)
        if not found:
            raise OSError(f"There is no file matching {query}.")
        path = Path(found[0]).resolve()
        if path.suffix.lower() not in ALLOWED or not path.is_file():
            raise OSError("That file can't be opened.")
        if self._root.resolve() not in path.parents:
            raise OSError("That file is outside your home folder.")
        (self._opener or _open_default)(path)
        others = len(found) - 1
        extra = f" I also found {others} other{'s' if others != 1 else ''}." if others else ""
        return f"Opening {path.name}.{extra}"

    def _do_recent_downloads(self):
        try:
            entries = [e for e in os.scandir(self._downloads)
                       if not e.name.startswith(".") and e.is_file(follow_symlinks=False)]
        except OSError as error:
            raise OSError("I couldn't read your Downloads folder.") from error
        if not entries:
            return "Your Downloads folder is empty."

        def modified(entry):
            try:
                return entry.stat().st_mtime
            except OSError:
                return 0

        entries.sort(key=modified, reverse=True)
        return "Your newest downloads are: " + ", ".join(e.name for e in entries[:5]) + "."


def _find(match):
    query = " ".join(match.group("q").split())[:80]
    return ("file_access", "find_files", {"query": query}) if _tokens(query) else None


def _open(match):
    query = " ".join(match.group("q").split())[:80]
    return ("file_access", "open_file", {"query": query}) if _tokens(query) else None


_NOUN = r"(?:file|document|doc|pdf|spreadsheet|presentation|photo|picture|song|video)"
RULES = [
    (rf"(?:find|locate|look for|search for|where is|where's)(?: me)?(?: my| the)? (?P<q>.+?) {_NOUN}", _find),
    (rf"open(?: up)?(?: my| the)? (?P<q>.+?) {_NOUN}", _open),
    (r"(?:what(?:'s| is)|show(?: me)?|list)(?: in)?(?: my| the)? (?:latest|newest|recent|last) downloads?"
     r"|what did i (?:just )?download(?: recently| lately)?",
     lambda m: ("file_access", "recent_downloads", {})),
]


def build(core):
    home = Path(getattr(core, "home", None) or Path.home())
    return Feature(skills=[FileSkill(home, home / "Downloads")], rules=RULES)
