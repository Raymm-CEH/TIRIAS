"""Live lookups (weather and exchange rates) and the world clock.

Lookups go to three fixed websites over HTTPS, are OFF until you switch them on, and every
answer says it came from online. The world clock needs no internet.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tirias.features.base import NO_ARGS, PLAIN_TEXT, Feature, FeatureSkill, text_schema

ALLOWED_HOSTS = frozenset({"api.open-meteo.com", "geocoding-api.open-meteo.com", "open.er-api.com"})
OFF_MESSAGE = "Live lookups are off. Say 'turn on live lookups' to allow it."


def _config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "tirias" / "live.json"


def live_enabled(path=None):
    try:
        data = json.loads(Path(path or _config_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(data, dict) and data.get("enabled") is True


def write_live(enabled, path=None):
    target = Path(path or _config_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps({"enabled": bool(enabled)}), encoding="utf-8")
    os.replace(temporary, target)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_json(url, timeout=6.0, max_bytes=300_000):
    """Fetch JSON from one of the allowed hosts only: HTTPS, no redirects, small answers."""
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError as error:
        raise OSError("That address is not allowed.") from error
    if parts.scheme != "https" or host not in ALLOWED_HOSTS or port not in (None, 443):
        raise OSError("That address is not allowed.")
    request = urllib.request.Request(
        url, headers={"User-Agent": "TIRIAS/0.9 (personal assistant)", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as response:
            raw = response.read(max_bytes + 1)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise OSError("The online service could not be reached.") from error
    if len(raw) > max_bytes:
        raise OSError("The online answer was too large.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        raise OSError("The online service sent something I couldn't read.") from error


WEATHER_WORDS = {
    0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
    61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers",
    81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers",
    95: "a thunderstorm", 96: "a thunderstorm with hail", 99: "a thunderstorm with hail",
}
CODE_NAMES = {
    "USD": "US dollars", "EUR": "euros", "GBP": "British pounds", "KES": "Kenyan shillings",
    "ZAR": "South African rand", "UGX": "Ugandan shillings", "TZS": "Tanzanian shillings",
    "RWF": "Rwandan francs", "ETB": "Ethiopian birr", "NGN": "Nigerian naira", "GHS": "Ghanaian cedis",
    "AED": "UAE dirhams", "INR": "Indian rupees", "CNY": "Chinese yuan", "JPY": "Japanese yen",
    "CAD": "Canadian dollars", "AUD": "Australian dollars", "CHF": "Swiss francs",
    "EGP": "Egyptian pounds", "SAR": "Saudi riyals",
}
NAME_TO_CODE = {
    "usd": "USD", "dollar": "USD", "dollars": "USD", "us dollar": "USD", "us dollars": "USD",
    "american dollars": "USD", "bucks": "USD",
    "eur": "EUR", "euro": "EUR", "euros": "EUR",
    "gbp": "GBP", "pound": "GBP", "pounds": "GBP", "british pound": "GBP", "british pounds": "GBP",
    "sterling": "GBP",
    "kes": "KES", "ksh": "KES", "shilling": "KES", "shillings": "KES", "kenyan shilling": "KES",
    "kenyan shillings": "KES", "kenya shilling": "KES", "kenya shillings": "KES",
    "zar": "ZAR", "rand": "ZAR", "south african rand": "ZAR",
    "ugx": "UGX", "ugandan shilling": "UGX", "ugandan shillings": "UGX",
    "tzs": "TZS", "tanzanian shilling": "TZS", "tanzanian shillings": "TZS",
    "rwf": "RWF", "rwandan franc": "RWF", "rwandan francs": "RWF",
    "etb": "ETB", "birr": "ETB", "ngn": "NGN", "naira": "NGN", "ghs": "GHS", "cedi": "GHS", "cedis": "GHS",
    "aed": "AED", "dirham": "AED", "dirhams": "AED", "inr": "INR", "indian rupee": "INR",
    "indian rupees": "INR", "cny": "CNY", "yuan": "CNY", "rmb": "CNY", "jpy": "JPY", "yen": "JPY",
    "cad": "CAD", "canadian dollar": "CAD", "canadian dollars": "CAD",
    "aud": "AUD", "australian dollar": "AUD", "australian dollars": "AUD",
    "chf": "CHF", "swiss franc": "CHF", "swiss francs": "CHF",
    "egp": "EGP", "egyptian pound": "EGP", "egyptian pounds": "EGP",
    "sar": "SAR", "riyal": "SAR", "riyals": "SAR", "saudi riyal": "SAR", "saudi riyals": "SAR",
}
CITY_ZONES = {
    "nairobi": "Africa/Nairobi", "mombasa": "Africa/Nairobi", "kenya": "Africa/Nairobi",
    "kampala": "Africa/Kampala", "dar es salaam": "Africa/Dar_es_Salaam", "kigali": "Africa/Kigali",
    "addis ababa": "Africa/Addis_Ababa", "lagos": "Africa/Lagos", "accra": "Africa/Accra",
    "cairo": "Africa/Cairo", "johannesburg": "Africa/Johannesburg", "cape town": "Africa/Johannesburg",
    "kinshasa": "Africa/Kinshasa", "london": "Europe/London", "uk": "Europe/London",
    "england": "Europe/London", "paris": "Europe/Paris", "berlin": "Europe/Berlin",
    "madrid": "Europe/Madrid", "rome": "Europe/Rome", "moscow": "Europe/Moscow",
    "istanbul": "Europe/Istanbul", "dubai": "Asia/Dubai", "mumbai": "Asia/Kolkata",
    "delhi": "Asia/Kolkata", "karachi": "Asia/Karachi", "dhaka": "Asia/Dhaka", "bangkok": "Asia/Bangkok",
    "singapore": "Asia/Singapore", "hong kong": "Asia/Hong_Kong", "beijing": "Asia/Shanghai",
    "shanghai": "Asia/Shanghai", "tokyo": "Asia/Tokyo", "japan": "Asia/Tokyo", "seoul": "Asia/Seoul",
    "sydney": "Australia/Sydney", "melbourne": "Australia/Melbourne", "auckland": "Pacific/Auckland",
    "new york": "America/New_York", "washington": "America/New_York", "chicago": "America/Chicago",
    "los angeles": "America/Los_Angeles", "san francisco": "America/Los_Angeles",
    "toronto": "America/Toronto", "mexico city": "America/Mexico_City", "sao paulo": "America/Sao_Paulo",
}
_CUR = "|".join(re.escape(name) for name in sorted(NAME_TO_CODE, key=len, reverse=True))
_AMT = r"(?P<a>\d[\d,]*(?:\.\d+)?)"


def zone_for(place):
    return CITY_ZONES.get(" ".join(str(place).lower().split()))


def _amount(value):
    return f"{int(value):,}" if float(value).is_integer() else f"{value:,.2f}".rstrip("0").rstrip(".")


def _money(value):
    if value >= 100:
        return f"{value:,.0f}"
    return f"{value:,.2f}" if value >= 1 else f"{value:.4f}"


class LiveInfoSkill(FeatureSkill):
    SKILL_ID = "live_info"
    NAME = "Live Lookups"
    DESCRIPTION = "Look up the weather and exchange rates online, from fixed websites, only when switched on."
    PERMISSION = "network.read"
    PRIVATE = ("get_weather",)
    SCHEMAS = {
        "get_weather": {
            "type": "object",
            "properties": {"place": {"type": "string", "minLength": 1, "maxLength": 100, "pattern": PLAIN_TEXT}},
            "additionalProperties": False,
        },
        "convert_currency": {
            "type": "object",
            "properties": {
                "amount": {"type": "number", "exclusiveMinimum": 0, "maximum": 1000000000},
                "from_code": {"type": "string", "pattern": "^[A-Z]{3}$"},
                "to_code": {"type": "string", "pattern": "^[A-Z]{3}$"},
            },
            "required": ["amount", "from_code", "to_code"],
            "additionalProperties": False,
        },
    }

    def __init__(self, fetch=None, enabled=None, home_place=None, clock=time.monotonic):
        super().__init__()
        self._fetch = fetch
        self._enabled = enabled or live_enabled
        self._home = home_place or (lambda: "")
        self._clock = clock
        self._cache = {}

    def _get(self, url):
        return (self._fetch or fetch_json)(url)

    def _require_on(self):
        if not self._enabled():
            raise OSError(OFF_MESSAGE)

    def _do_get_weather(self, place=""):
        self._require_on()
        place = (place or "").strip() or (self._home() or "").strip()
        if not place:
            raise OSError("Which city? You can say it, or tell me: remember that my home city is Mombasa.")
        query = urllib.parse.urlencode({"name": place, "count": 1, "language": "en", "format": "json"})
        found = self._get("https://geocoding-api.open-meteo.com/v1/search?" + query)
        results = found.get("results") if isinstance(found, dict) else None
        if not results or not isinstance(results[0], dict):
            raise OSError(f"I couldn't find a place called {place}.")
        spot = results[0]
        try:
            latitude, longitude = float(spot["latitude"]), float(spot["longitude"])
        except (KeyError, TypeError, ValueError) as error:
            raise OSError("The place lookup gave an unusable answer.") from error
        params = urllib.parse.urlencode({
            "latitude": f"{latitude:.4f}", "longitude": f"{longitude:.4f}",
            "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": "auto", "forecast_days": 1,
        }, safe=",")
        data = self._get("https://api.open-meteo.com/v1/forecast?" + params)
        current = data.get("current") if isinstance(data, dict) else None
        if not isinstance(current, dict) or not isinstance(current.get("temperature_2m"), (int, float)):
            raise OSError("The weather service gave an unusable answer.")
        daily = data.get("daily") if isinstance(data.get("daily"), dict) else {}

        def first(key):
            values = daily.get(key)
            return values[0] if isinstance(values, list) and values and isinstance(values[0], (int, float)) else None

        temperature, feels = current["temperature_2m"], current.get("apparent_temperature")
        words = WEATHER_WORDS.get(current.get("weather_code"))
        high, low, rain = first("temperature_2m_max"), first("temperature_2m_min"), first("precipitation_probability_max")
        where = spot.get("name") or place
        if spot.get("country"):
            where += f", {spot['country']}"
        text = f"In {where} it's {temperature:.0f} degrees"
        if words:
            text += f" and {words}"
        if isinstance(feels, (int, float)) and abs(feels - temperature) >= 2:
            text += f", feeling like {feels:.0f}"
        text += "."
        if high is not None and low is not None:
            text += f" Today's high is {high:.0f} and the low is {low:.0f}"
            if rain is not None:
                text += f", with a {rain:.0f} percent chance of rain"
            text += "."
        return text + " (Open-Meteo)"

    def _rates(self, base):
        now = self._clock()
        cached = self._cache.get(base)
        if cached and now - cached[0] < 6 * 3600:
            return cached[1], cached[2]
        data = self._get(f"https://open.er-api.com/v6/latest/{base}")
        if not isinstance(data, dict) or data.get("result") != "success" or not isinstance(data.get("rates"), dict):
            raise OSError(f"I couldn't get rates for {base}.")
        updated = str(data.get("time_last_update_utc", ""))[:16].strip(" ,")
        self._cache[base] = (now, data["rates"], updated)
        return data["rates"], updated

    def _do_convert_currency(self, amount, from_code, to_code):
        self._require_on()
        if from_code == to_code:
            raise OSError("Those are the same currency.")
        rates, updated = self._rates(from_code)
        rate = rates.get(to_code)
        if not isinstance(rate, (int, float)) or rate <= 0:
            raise OSError(f"I don't have a rate for {to_code}.")
        text = (f"{_amount(amount)} {CODE_NAMES.get(from_code, from_code)} is about "
                f"{_money(amount * rate)} {CODE_NAMES.get(to_code, to_code)}. "
                "Indicative rate from ExchangeRate-API")
        return text + (f", updated {updated}." if updated else ".")


class LiveSettingsSkill(FeatureSkill):
    SKILL_ID = "live_settings"
    NAME = "Live Lookup Settings"
    DESCRIPTION = "Switch online lookups on or off."
    PERMISSION = "files.write"
    SCHEMAS = {"enable_live": NO_ARGS, "disable_live": NO_ARGS, "live_status": NO_ARGS}
    SENSITIVE = ("enable_live",)
    QUESTIONS = {"enable_live": "Allow me to look things up online? Only weather and exchange rates, from fixed websites."}

    def __init__(self, config_path=None):
        super().__init__()
        self._path = config_path or _config_path

    def _do_enable_live(self):
        write_live(True, self._path())
        return "Live lookups are on. I will say when an answer comes from online."

    def _do_disable_live(self):
        write_live(False, self._path())
        return "Live lookups are off."

    def _do_live_status(self):
        return "Live lookups are on." if live_enabled(self._path()) else "Live lookups are off."


class WorldTimeSkill(FeatureSkill):
    SKILL_ID = "world_time"
    NAME = "World Clock"
    DESCRIPTION = "Tell the time in another city. Works offline."
    PERMISSION = "system.read"
    SCHEMAS = {"world_time": text_schema("place", 60)}

    def __init__(self, now=None):
        super().__init__()
        self._now = now or (lambda: datetime.now(timezone.utc))

    def _do_world_time(self, place):
        name = zone_for(place)
        if name is None:
            raise OSError(f"I don't know the time zone for {place}.")
        try:
            local = self._now().astimezone(ZoneInfo(name))
        except ZoneInfoNotFoundError as error:
            raise OSError("This computer has no time zone data.") from error
        clock = local.strftime("%I:%M %p").lstrip("0")
        return f"In {' '.join(place.split()).title()} it is {clock} on {local:%A}."


def make_rules(enabled):
    def currency(match):
        groups = match.groupdict()
        try:
            amount = float(groups["a"].replace(",", "")) if groups.get("a") else 1.0
        except ValueError:
            return None
        source = NAME_TO_CODE.get(groups["f"].lower())
        target = NAME_TO_CODE.get(groups["t"].lower())
        if not source or not target or source == target or not 0 < amount <= 1e9:
            return None
        return ("live_info", "convert_currency", {"amount": amount, "from_code": source, "to_code": target})

    def weather(match):
        if not enabled():
            return None  # falls through to the browser-search weather shortcut
        place = " ".join((match.groupdict().get("p") or "").split())
        place = re.sub(r"\s+(?:today|now|right now|tonight|at the moment)$", "", place, flags=re.IGNORECASE).strip()
        return ("live_info", "get_weather", {"place": place[:100]} if place else {})

    def clock(match):
        place = " ".join(match.group("p").split())[:60]
        return ("world_time", "world_time", {"place": place}) if place else None

    def fixed(skill, action):
        return lambda match: (skill, action, {})

    return [
        (rf"(?:what(?:'s| is)|how much is|convert|change) {_AMT} ?(?P<f>{_CUR}) (?:in|to|into) (?P<t>{_CUR})", currency),
        (rf"(?:what(?:'s| is) )?(?:the )?(?:exchange )?rate (?:from |of )?(?P<f>{_CUR}) (?:to|into|against) (?P<t>{_CUR})", currency),
        (rf"(?:what(?:'s| is) )?(?:the )?(?P<f>{_CUR}) (?:to|into) (?P<t>{_CUR}) (?:exchange )?rate", currency),
        (r"(?:what(?:'s| is)|how(?:'s| is)) (?:the )?weather(?: like)?"
         r"(?: (?:today|now|right now|outside|at the moment))?(?: in (?P<p>.+))?", weather),
        (r"(?:will it|is it going to|is it) rain(?:ing)?(?: (?:today|now|tonight))?(?: in (?P<p>.+))?", weather),
        (r"(?:give me )?(?:the )?weather(?: report| forecast)? (?:for|in) (?P<p>.+)", weather),
        (r"(?:what(?:'s| is) the time|what time is it(?: right now)?|tell me the time) in (?P<p>.+)", clock),
        (r"(?:turn on|enable|allow|switch on) live lookups?", fixed("live_settings", "enable_live")),
        (r"(?:turn off|disable|stop|switch off) live lookups?", fixed("live_settings", "disable_live")),
        (r"(?:are|is) live lookups? (?:on|off|enabled|allowed)|live lookups? status",
         fixed("live_settings", "live_status")),
    ]


def build(core):
    def home():
        for key in ("home city", "city", "my city", "location", "home town", "hometown", "home"):
            try:
                value = core.memory.recall(key)
            except Exception:
                value = None
            if value:
                return re.sub(r"^(?:i live in|i am in|i'm in|in)\s+", "", value.strip(), flags=re.IGNORECASE)[:100]
        return ""

    return Feature(
        skills=[LiveInfoSkill(home_place=home), LiveSettingsSkill(), WorldTimeSkill()],
        rules=make_rules(live_enabled),
    )
