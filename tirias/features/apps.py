"""Open the text editor by voice, through the approved-application skill."""

from tirias.features.base import Feature

RULES = [(
    r"open (?:the |my )?(?:text editor|editor|mousepad|notepad)",
    lambda m: ("application_control", "launch_application", {"app_id": "mousepad"}),
)]


def build(core):
    return Feature(skills=[], rules=RULES)
