"""Website shortcuts, YouTube/Wikipedia/Maps searches, directions and weather (opens Firefox)."""

import re
from urllib.parse import quote_plus

from tirias.features.base import PLAIN_TEXT, Feature, FeatureSkill, text_schema
from tirias.skill_system.web_skill import SEARCH_URL, _open_in_firefox

SITES = {
    "youtube": "https://www.youtube.com/", "gmail": "https://mail.google.com/",
    "maps": "https://www.google.com/maps", "github": "https://github.com/",
    "drive": "https://drive.google.com/", "calendar": "https://calendar.google.com/",
    "whatsapp": "https://web.whatsapp.com/", "wikipedia": "https://en.wikipedia.org/",
    "translate": "https://translate.google.com/", "spotify": "https://open.spotify.com/",
}
LABELS = {
    "youtube": "YouTube", "gmail": "Gmail", "maps": "Google Maps", "github": "GitHub",
    "drive": "Google Drive", "calendar": "Google Calendar", "whatsapp": "WhatsApp Web",
    "wikipedia": "Wikipedia", "translate": "Google Translate", "spotify": "Spotify",
}
SEARCH_BASES = {
    "youtube": "https://www.youtube.com/results?search_query=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "maps": "https://www.google.com/maps/search/",
}
NAMES = {
    "youtube": "youtube", "gmail": "gmail", "google mail": "gmail", "google maps": "maps",
    "maps": "maps", "github": "github", "google drive": "drive", "drive": "drive",
    "google calendar": "calendar", "calendar": "calendar", "whatsapp": "whatsapp",
    "whatsapp web": "whatsapp", "wikipedia": "wikipedia", "google translate": "translate",
    "translate": "translate", "spotify": "spotify",
}


class WebShortcutsSkill(FeatureSkill):
    SKILL_ID = "web_shortcuts"
    NAME = "Web Shortcuts"
    DESCRIPTION = "Open well-known websites and searches in the approved browser."
    PERMISSION = "network.read"
    PRIVATE = ("search_site", "directions", "weather")
    SCHEMAS = {
        "open_site": {
            "type": "object",
            "properties": {"site": {"type": "string", "enum": sorted(SITES)}},
            "required": ["site"],
            "additionalProperties": False,
        },
        "search_site": {
            "type": "object",
            "properties": {
                "site": {"type": "string", "enum": sorted(SEARCH_BASES)},
                "query": {"type": "string", "minLength": 1, "maxLength": 200, "pattern": PLAIN_TEXT},
            },
            "required": ["site", "query"],
            "additionalProperties": False,
        },
        "directions": text_schema("place", 150),
        "weather": {
            "type": "object",
            "properties": {"place": {"type": "string", "minLength": 1, "maxLength": 100,
                                     "pattern": PLAIN_TEXT}},
            "additionalProperties": False,
        },
    }

    def __init__(self, opener=None):
        super().__init__()
        self._opener = opener

    def _go(self, url):
        (self._opener or _open_in_firefox)(url)

    def _do_open_site(self, site):
        self._go(SITES[site])
        return f"Opening {LABELS[site]}."

    def _do_search_site(self, site, query):
        self._go(SEARCH_BASES[site] + quote_plus(query))
        return f"Searching {LABELS[site]} for {query}."

    def _do_directions(self, place):
        self._go("https://www.google.com/maps/dir/?api=1&destination=" + quote_plus(place))
        return f"Getting directions to {place}."

    def _do_weather(self, place=""):
        self._go(SEARCH_URL + quote_plus(f"weather {place}".strip()))
        return f"Looking up the weather{' in ' + place if place else ''}."


def _clean(text, limit):
    return " ".join(str(text).split())[:limit]


def _open(match):
    site = NAMES.get(match.group("s").lower())
    return None if site is None else ("web_shortcuts", "open_site", {"site": site})


def _search(site):
    return lambda m: ("web_shortcuts", "search_site", {"site": site, "query": _clean(m.group("q"), 200)})


def _directions(match):
    return ("web_shortcuts", "directions", {"place": _clean(match.group("q"), 150)})


def _weather(match):
    place = match.group("p")
    return ("web_shortcuts", "weather", {"place": _clean(place, 100)} if place else {})


_SITE_NAMES = "|".join(re.escape(name) for name in sorted(NAMES, key=len, reverse=True))
RULES = [
    (r"(?:open|go to|launch|start|take me to)(?: the| my)? (?P<s>" + _SITE_NAMES
     + r")(?: website| site| page| app)?", _open),
    (r"(?:search )?youtube for (?P<q>.+)", _search("youtube")),
    (r"search (?:on )?youtube (?:for )?(?P<q>.+)", _search("youtube")),
    (r"play (?P<q>.+) on youtube", _search("youtube")),
    (r"(?:search )?wikipedia for (?P<q>.+)", _search("wikipedia")),
    (r"look up (?P<q>.+) on wikipedia", _search("wikipedia")),
    (r"(?:search )?(?:google )?maps for (?P<q>.+)", _search("maps")),
    (r"(?:find|show me|show) (?P<q>.+) on (?:google )?maps", _search("maps")),
    (r"(?:get me )?directions to (?P<q>.+)", _directions),
    (r"(?:navigate|route) to (?P<q>.+)", _directions),
    (r"how (?:do i get|to get) to (?P<q>.+)", _directions),
    (r"(?:what(?:'s| is) )?(?:the )?weather(?: like)?(?: today| now| right now| outside)?"
     r"(?: in (?P<p>.+))?", _weather),
    (r"how(?:'s| is) the weather(?: in (?P<p>.+))?", _weather),
]


def build(core):
    return Feature(skills=[WebShortcutsSkill()], rules=RULES)
