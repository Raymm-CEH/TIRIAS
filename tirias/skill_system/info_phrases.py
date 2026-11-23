"""Turn explicit status and screenshot commands into gateway requests (whole sentences only)."""

import re

from tirias.skill_system.system_phrases import _clean

_RULES = [
    (r"(?:(?:how(?: is|'s)|what(?: is|'s)) (?:the |my )?battery(?: level| status| percentage| life)?"
     r"|(?:the |my )?battery(?: level| status| percentage| life)?"
     r"|how much battery(?: life)?(?: do i have| is left| is there)?(?: left)?|battery left)",
     "system_info", "get_battery"),
    (r"(?:how much (?:memory|ram)(?: is| do i have)?(?: free| left| available)?"
     r"|how much (?:memory|ram) am i using|(?:memory|ram) (?:usage|status|left|free)"
     r"|how(?: is|'s) (?:my |the )?(?:memory|ram))",
     "system_info", "get_memory"),
    (r"(?:how much (?:disk |storage |drive )?(?:space|storage)(?: is| do i have)?"
     r"(?: free| left| available)?(?: on (?:my |the )?(?:disk|drive|computer|laptop))?"
     r"|(?:disk|storage|drive) (?:space|usage|status)|storage left)",
     "system_info", "get_disk"),
    (r"(?:(?:cpu|processor) (?:usage|load|status)|how(?: is|'s) (?:my |the )?(?:cpu|processor)"
     r"|how busy is (?:my |the )?(?:cpu|processor|computer))",
     "system_info", "get_cpu"),
    (r"(?:(?:take|grab|capture|make) (?:a |the |my )?(?:screenshot|screen shot|screen capture)"
     r"|screenshot|screen capture|(?:take|grab|capture) (?:a |the )?(?:picture|photo|snapshot) of (?:the |my )?screen"
     r"|capture (?:the |my )?screen)",
     "screenshot", "take_screenshot"),
]
_COMPILED = [(re.compile(pattern), skill, action) for pattern, skill, action in _RULES]


def parse_info_request(text):
    """Return (skill_id, action, {}) for an explicit status or screenshot command, else None."""
    cleaned = _clean(text)
    if not cleaned:
        return None
    for pattern, skill, action in _COMPILED:
        if pattern.fullmatch(cleaned):
            return (skill, action, {})
    return None
