import pytest

from tirias.butler_style import PREFIXES, butlerize


@pytest.mark.parametrize("text,count,expected", [
    ("Volume up.", 0, "Very good, sir. Volume up."),
    ("Opening browser.", 1, "Certainly, sir. Opening browser."),
    ("Note saved.", 2, "Right away, sir. Note saved."),
    ("Note saved.", 3, "Very good, sir. Note saved."),
    ("I couldn't open settings: Denied.", 0, "I'm afraid I couldn't open settings: Denied."),
    ("I couldn't do that: No players found.", 4, "I'm afraid I couldn't do that: No players found."),
    ("Close the window 'Notes'? Say 'yes' to confirm.", 0, "Close the window 'Notes'? Say 'yes' to confirm."),
    ("The system time is 2026-12-01 16:00:00 EST, and the weather is fine.", 0,
     "The system time is 2026-12-01 16:00:00 EST, and the weather is fine."),
    ("I'll keep listening.", 0, "I'll keep listening."),
    ("Very good, sir. Already styled.", 0, "Very good, sir. Already styled."),
    ("", 0, ""),
])
def test_butlerize(text, count, expected):
    assert butlerize(text, count) == expected


def test_prefix_list_is_not_empty():
    assert len(PREFIXES) >= 3
