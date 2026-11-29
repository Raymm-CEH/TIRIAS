"""Calculator and unit conversion. Pure arithmetic: nothing here is ever run as code."""

import ast
import operator
import re

from tirias.features.base import (COMPOUND, NUMBER_WORDS, Feature, FeatureSkill, to_int)

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
    ast.Pow: operator.pow,
}


def _eval(node, depth):
    if depth > 30:
        raise ValueError("too deep")
    if isinstance(node, ast.Constant):
        if type(node.value) in (int, float):
            return node.value
        raise ValueError("unsupported value")
    if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
        value = _eval(node.operand, depth + 1)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left = _eval(node.left, depth + 1)
        right = _eval(node.right, depth + 1)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise ValueError("too big")
        result = _OPS[type(node.op)](left, right)
        if isinstance(result, complex) or abs(result) > 1e18:
            raise ValueError("unsupported result")
        return result
    raise ValueError("unsupported expression")


def safe_eval(expression):
    """Evaluate plain arithmetic only. Raises ValueError, SyntaxError or ZeroDivisionError."""
    if len(expression) > 100:
        raise ValueError("too long")
    return _eval(ast.parse(expression.strip(), mode="eval").body, 0)


def format_number(value):
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.6g}"
    return str(value)


_COMPOUND = re.compile(r"\b" + COMPOUND + r"\b")
_WORD_NUMBER = re.compile(r"\b(?:" + NUMBER_WORDS + r")\b")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?) percent of (\d+(?:\.\d+)?)")
_SPOKEN = [
    (r"\bto the power of\b|\braised to\b", " ** "),
    (r"\bmultiplied by\b|\btimes\b", " * "),
    (r"\bdivided by\b|\bover\b", " / "),
    (r"\bplus\b", " + "),
    (r"\bminus\b", " - "),
    (r"\bmod(?:ulo)?\b", " % "),
    (r"\bsquared\b", " **2 "),
    (r"\bcubed\b", " **3 "),
    (r"(?<=\d)\s*x\s*(?=\d)", " * "),
]


def to_expression(text):
    """Turn 'fifteen times 23' into '15 * 23', or None if it is not plain arithmetic."""
    t = " " + str(text).lower().replace(",", "") + " "
    t = _COMPOUND.sub(lambda m: str(to_int(m.group(0))), t)
    t = _WORD_NUMBER.sub(lambda m: str(to_int(m.group(0))), t)
    t = _PERCENT.sub(r"(\1/100)*\2", t)
    for pattern, replacement in _SPOKEN:
        t = re.sub(pattern, replacement, t)
    t = " ".join(t.split())
    if not re.fullmatch(r"[0-9+\-*/%(). ]{1,100}", t):
        return None
    if not re.search(r"\d", t) or not re.search(r"[+\-*/%]", t):
        return None
    return t


UNITS = {
    "m": ("length", 1.0, "meters"), "km": ("length", 1000.0, "kilometers"),
    "cm": ("length", 0.01, "centimeters"), "mm": ("length", 0.001, "millimeters"),
    "mi": ("length", 1609.344, "miles"), "yd": ("length", 0.9144, "yards"),
    "ft": ("length", 0.3048, "feet"), "in": ("length", 0.0254, "inches"),
    "kg": ("mass", 1.0, "kilograms"), "g": ("mass", 0.001, "grams"),
    "lb": ("mass", 0.45359237, "pounds"), "oz": ("mass", 0.028349523125, "ounces"),
    "l": ("volume", 1.0, "liters"), "ml": ("volume", 0.001, "milliliters"),
    "gal": ("volume", 3.785411784, "gallons"), "cup": ("volume", 0.2365882365, "cups"),
    "c": ("temp", None, "degrees Celsius"), "f": ("temp", None, "degrees Fahrenheit"),
    "k": ("temp", None, "kelvin"),
}
_SPOKEN_UNITS = {
    "m": ["meter", "meters", "metre", "metres"],
    "km": ["kilometer", "kilometers", "kilometre", "kilometres", "km"],
    "cm": ["centimeter", "centimeters", "centimetre", "centimetres", "cm"],
    "mm": ["millimeter", "millimeters", "millimetre", "millimetres", "mm"],
    "mi": ["mile", "miles"], "yd": ["yard", "yards"], "ft": ["foot", "feet", "ft"],
    "in": ["inch", "inches"],
    "kg": ["kilogram", "kilograms", "kilo", "kilos", "kg"], "g": ["gram", "grams"],
    "lb": ["pound", "pounds", "lb", "lbs"], "oz": ["ounce", "ounces", "oz"],
    "l": ["liter", "liters", "litre", "litres"],
    "ml": ["milliliter", "milliliters", "millilitre", "millilitres", "ml"],
    "gal": ["gallon", "gallons"], "cup": ["cup", "cups"],
    "c": ["celsius", "centigrade", "degrees celsius", "degree celsius"],
    "f": ["fahrenheit", "degrees fahrenheit", "degree fahrenheit"],
    "k": ["kelvin", "kelvins"],
}
NAMES = {spoken: canonical for canonical, names in _SPOKEN_UNITS.items() for spoken in names}
_ABSOLUTE_ZERO = "That is below absolute zero."


def _temperature(value, source, target):
    celsius = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[source]
    if celsius < -273.15:
        raise OSError(_ABSOLUTE_ZERO)
    return {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[target]


class CalculatorSkill(FeatureSkill):
    SKILL_ID = "calculator"
    NAME = "Calculator"
    DESCRIPTION = "Do arithmetic and convert units (read only)."
    PERMISSION = "system.read"
    SCHEMAS = {
        "calculate": {
            "type": "object",
            "properties": {"expression": {"type": "string", "pattern": r"^[0-9+\-*/%(). ]{1,100}$"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
        "convert_units": {
            "type": "object",
            "properties": {
                "value": {"type": "number", "minimum": -1e12, "maximum": 1e12},
                "from_unit": {"type": "string", "enum": sorted(UNITS)},
                "to_unit": {"type": "string", "enum": sorted(UNITS)},
            },
            "required": ["value", "from_unit", "to_unit"],
            "additionalProperties": False,
        },
    }

    def _do_calculate(self, expression):
        try:
            value = safe_eval(expression)
        except ZeroDivisionError as error:
            raise OSError("You can't divide by zero.") from error
        except (ValueError, SyntaxError, OverflowError, RecursionError, MemoryError) as error:
            raise OSError("I couldn't work that out.") from error
        return f"The answer is {format_number(value)}."

    def _do_convert_units(self, value, from_unit, to_unit):
        from_dim, from_factor, from_name = UNITS[from_unit]
        to_dim, to_factor, to_name = UNITS[to_unit]
        if from_dim != to_dim:
            raise OSError(f"I can't convert {from_name} to {to_name}.")
        if from_dim == "temp":
            result = _temperature(value, from_unit, to_unit)
        else:
            result = value * from_factor / to_factor
        return f"{value:g} {from_name} is about {result:.4g} {to_name}."


def _canonical(name):
    return NAMES.get(" ".join(str(name).lower().split()))


def _convert(match):
    source, target = _canonical(match.group("f")), _canonical(match.group("t"))
    if not source or not target:
        return None
    raw = match.group("v").lower()
    try:
        value = 1.0 if raw in ("a", "an", "one") else float(raw)
    except ValueError:
        return None
    return ("calculator", "convert_units", {"value": value, "from_unit": source, "to_unit": target})


def _calc(match):
    expression = to_expression(match.group("e"))
    return None if expression is None else ("calculator", "calculate", {"expression": expression})


_VALUE = r"-?\d+(?:\.\d+)?"
RULES = [
    (r"(?:convert|change) (?P<v>" + _VALUE + r") (?P<f>[a-z ]+?) (?:to|into|in) (?P<t>[a-z ]+)", _convert),
    (r"what(?:'s| is) (?P<v>" + _VALUE + r") (?P<f>[a-z ]+?) (?:in|to) (?P<t>[a-z ]+)", _convert),
    (r"how (?:many|much) (?P<t>[a-z ]+?) (?:are |is )?(?:there )?in (?P<v>" + _VALUE + r"|an?|one) (?P<f>[a-z ]+)", _convert),
    (r"(?:what(?:'s| is)|calculate|compute|work out|how much is) (?P<e>.+)", _calc),
]


def build(core):
    return Feature(skills=[CalculatorSkill()], rules=RULES)
