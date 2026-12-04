"""A butler's daily briefing, built from other skills. Each part still goes through the gateway."""

from datetime import datetime

from tirias.features.base import NO_ARGS, Feature, FeatureSkill

PARTS = (
    ("utilities", "get_date"),
    ("system_info", "get_battery"),
    ("notes", "list_tasks"),
    ("timers", "time_left"),
)
SKIP = {"Nothing is running.", "Your to-do list is empty."}


class BriefingSkill(FeatureSkill):
    SKILL_ID = "briefing"
    NAME = "Daily Briefing"
    DESCRIPTION = "Give the date, battery, tasks and timers in one go."
    PERMISSION = "system.read"
    SCHEMAS = {"daily_briefing": NO_ARGS}

    def __init__(self, gateway, now=None):
        super().__init__()
        self._gateway = gateway
        self._now = now or datetime.now

    def _do_daily_briefing(self):
        hour = self._now().hour
        part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        pieces = [f"Good {part}, sir."]
        gateway = self._gateway()
        for skill, action in PARTS:
            try:
                result = gateway.request(skill, action, {})
            except Exception:
                continue
            if result.allowed and result.message.startswith("Done: "):
                text = result.message[len("Done: "):]
                if text not in SKIP:
                    pieces.append(text)
        return " ".join(pieces)


RULES = [(
    r"good (?:morning|afternoon|evening)(?: (?:tirias|jarvis))?"
    r"|(?:give me |let me have )?(?:my |the )?(?:daily |morning )?briefing"
    r"|brief me|catch me up|start my day|what(?:'s| is) on my agenda",
    lambda m: ("briefing", "daily_briefing", {}),
)]


def build(core):
    return Feature(skills=[BriefingSkill(lambda: core.gateway)], rules=RULES)
