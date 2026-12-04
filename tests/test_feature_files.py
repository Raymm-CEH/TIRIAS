import os
from pathlib import Path

import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.files import RULES, FileSkill, search_files
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def touch(path, modified=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    if modified:
        os.utime(path, (modified, modified))
    return path


@pytest.fixture
def home(tmp_path):
    root = tmp_path / "home"
    touch(root / "Documents" / "budget 2026.xlsx", 2000)
    touch(root / "Documents" / "budget 2025.xlsx", 1000)
    touch(root / "Documents" / "notes.txt", 1500)
    touch(root / "Downloads" / "invoice.pdf", 1200)
    touch(root / "Downloads" / "setup.sh", 3000)
    touch(root / ".secret" / "budget hidden.pdf", 5000)
    touch(root / "node_modules" / "budget lib.pdf", 5000)
    touch(root / "Documents" / "deep" / "a" / "b" / "c" / "d" / "budget deep.pdf", 5000)
    outside = touch(tmp_path / "outside.pdf", 5000)
    (root / "Documents" / "link.pdf").symlink_to(outside)
    return root


def names(paths):
    return [Path(p).name for p in paths]


def test_search_ranks_newest_first_and_skips_the_rest(home):
    assert names(search_files(home, "budget")) == ["budget 2026.xlsx", "budget 2025.xlsx"]
    assert names(search_files(home, "budget 2025")) == ["budget 2025.xlsx"]
    assert names(search_files(home, "invoice")) == ["invoice.pdf"]


@pytest.mark.parametrize("query", ["link", "setup", "hidden", "lib", "deep", "the", "", "zebra"])
def test_search_ignores_links_scripts_hidden_and_far_away_files(home, query):
    assert search_files(home, query) == []


def test_search_stops_when_it_runs_out_of_time(home):
    ticks = iter(range(1000))
    assert search_files(home, "budget", seconds=0.0, clock=lambda: next(ticks)) == []


def make(tmp_path, home, opener=None, searcher=None, granted=("files.read",)):
    skill = FileSkill(home, home / "Downloads", opener=opener, searcher=searcher)
    gateway = SkillGateway(SkillManager(), (), audit_path=tmp_path / "audit.log")
    ok, errors = gateway.add_skill(skill, grantable=set(granted))
    assert ok, errors
    return gateway


def test_find(tmp_path, home):
    gateway = make(tmp_path, home)
    assert gateway.request("file_access", "find_files", {"query": "budget"}).message == \
        "Done: I found 2 files: budget 2026.xlsx and budget 2025.xlsx."
    assert gateway.request("file_access", "find_files", {"query": "budget 2025"}).message == \
        "Done: I found budget 2025.xlsx."
    assert gateway.request("file_access", "find_files", {"query": "zebra"}).message == \
        "Done: I couldn't find a file matching zebra."


def test_open_the_best_match(tmp_path, home):
    opened = []
    gateway = make(tmp_path, home, opener=opened.append)
    result = gateway.request("file_access", "open_file", {"query": "budget"})
    assert result.message == "Done: Opening budget 2026.xlsx. I also found 1 other."
    assert opened == [(home / "Documents" / "budget 2026.xlsx").resolve()]


def test_open_with_no_match(tmp_path, home):
    opened = []
    gateway = make(tmp_path, home, opener=opened.append)
    assert gateway.request("file_access", "open_file", {"query": "zebra"}).message == \
        "Failed: There is no file matching zebra."
    assert opened == []


def test_files_outside_home_and_scripts_are_never_opened(tmp_path, home):
    opened = []
    outside = make(tmp_path, home, opener=opened.append,
                   searcher=lambda root, query: [str(tmp_path / "outside.pdf")])
    assert outside.request("file_access", "open_file", {"query": "x"}).message == \
        "Failed: That file is outside your home folder."
    script = make(tmp_path, home, opener=opened.append,
                  searcher=lambda root, query: [str(home / "Downloads" / "setup.sh")])
    assert script.request("file_access", "open_file", {"query": "x"}).message == \
        "Failed: That file can't be opened."
    assert opened == []


def test_a_missing_opener_is_reported(tmp_path, home):
    def broken(path):
        raise OSError("xdg-open is not installed.")

    gateway = make(tmp_path, home, opener=broken)
    assert gateway.request("file_access", "open_file", {"query": "budget"}).message == \
        "Failed: xdg-open is not installed."


def test_recent_downloads(tmp_path, home):
    gateway = make(tmp_path, home)
    assert gateway.request("file_access", "recent_downloads", {}).message == \
        "Done: Your newest downloads are: setup.sh, invoice.pdf."
    empty = tmp_path / "empty"
    (empty / "Downloads").mkdir(parents=True)
    assert make(tmp_path, empty).request("file_access", "recent_downloads", {}).message == \
        "Done: Your Downloads folder is empty."
    assert make(tmp_path, tmp_path / "nothing").request("file_access", "recent_downloads", {}).message == \
        "Failed: I couldn't read your Downloads folder."


@pytest.mark.parametrize("arguments", [
    {"query": ""}, {"query": "a\nb"}, {"query": "x" * 81}, {"query": "x", "extra": 1}, {},
])
def test_bad_arguments_are_denied(tmp_path, home, arguments):
    opened = []
    gateway = make(tmp_path, home, opener=opened.append)
    assert not gateway.request("file_access", "open_file", arguments).allowed
    assert opened == []


def test_denied_without_permission(tmp_path, home):
    assert not make(tmp_path, home, granted=()).request("file_access", "find_files", {"query": "budget"}).allowed


def test_file_names_are_not_written_to_the_audit_log(tmp_path, home):
    make(tmp_path, home).request("file_access", "find_files", {"query": "budget"})
    assert "budget" not in (tmp_path / "audit.log").read_text()


@pytest.mark.parametrize("text,expected", [
    ("find my budget file", ("file_access", "find_files", {"query": "budget"})),
    ("where is my tax document", ("file_access", "find_files", {"query": "tax"})),
    ("look for the holiday photo", ("file_access", "find_files", {"query": "holiday"})),
    ("search for my cv pdf", ("file_access", "find_files", {"query": "cv"})),
    ("open the budget spreadsheet", ("file_access", "open_file", {"query": "budget"})),
    ("open my project presentation", ("file_access", "open_file", {"query": "project"})),
    ("what are my latest downloads", ("file_access", "recent_downloads", {})),
    ("what did I download recently", ("file_access", "recent_downloads", {})),
])
def test_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", [
    "search for spotify", "open my files", "open my documents folder", "open my browser", "find the file",
    "open the text editor", "what is a file", "who is elon musk", "",
])
def test_other_phrases_are_left_alone(text):
    assert find_request(ROUTE, text) is None
