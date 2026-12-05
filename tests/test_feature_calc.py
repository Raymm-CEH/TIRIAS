import pytest

from tirias.features import compile_rules, find_request
from tirias.features.base import Feature
from tirias.features.calc import RULES, CalculatorSkill, safe_eval, to_expression
from tirias.skill_system.gateway import SkillGateway
from tirias.skill_system.manager import SkillManager

ROUTE = compile_rules([Feature(skills=[], rules=RULES)])


def gateway(tmp_path, permissions=("system.read",)):
    manager = SkillManager()
    ok, errors = manager.register_skill(CalculatorSkill())
    assert ok, errors
    assert manager.enable_skill("calculator")
    return SkillGateway(manager, permissions, audit_path=tmp_path / "audit.log")


@pytest.mark.parametrize("expression,expected", [
    ("2+3*4", 14), ("(2+3)*4", 20), ("10/4", 2.5), ("2**10", 1024),
    ("-5+2", -3), ("7%3", 1), ("7//2", 3),
])
def test_safe_eval(expression, expected):
    assert safe_eval(expression) == expected


@pytest.mark.parametrize("expression", ["a+1", "[1]", "2**1000", "2**70", "(-8)**0.5"])
def test_unsafe_or_huge_expressions_are_refused(expression):
    with pytest.raises(ValueError):
        safe_eval(expression)


def test_division_by_zero():
    with pytest.raises(ZeroDivisionError):
        safe_eval("1/0")


@pytest.mark.parametrize("text,expected", [
    ("15 times 23", 345), ("twenty plus five", 25), ("12 divided by 4", 3), ("3 squared", 9),
    ("15 percent of 200", 30), ("2 to the power of 8", 256), ("3 x 4", 12),
    ("ten minus three", 7), ("1,000 plus 1", 1001), ("20 plus twenty five", 45),
])
def test_spoken_math(text, expected):
    assert safe_eval(to_expression(text)) == expected


@pytest.mark.parametrize("text", ["the capital of france", "5", "hello", "2000kes in zar", "import os"])
def test_non_math_is_not_an_expression(text):
    assert to_expression(text) is None


def test_calculate_through_the_gateway(tmp_path):
    gw = gateway(tmp_path)
    assert gw.request("calculator", "calculate", {"expression": "15 * 23"}).message == "Done: The answer is 345."
    assert gw.request("calculator", "calculate", {"expression": "1/0"}).message == "Failed: You can't divide by zero."
    assert gw.request("calculator", "calculate", {"expression": "2**1000"}).message == "Failed: I couldn't work that out."
    assert not gw.request("calculator", "calculate", {"expression": "__import__('os')"}).allowed


@pytest.mark.parametrize("value,source,target,expected", [
    (5, "mi", "km", "Done: 5 miles is about 8.047 kilometers."),
    (20, "c", "f", "Done: 20 degrees Celsius is about 68 degrees Fahrenheit."),
    (100, "f", "c", "Done: 100 degrees Fahrenheit is about 37.78 degrees Celsius."),
    (2, "kg", "lb", "Done: 2 kilograms is about 4.409 pounds."),
])
def test_conversions(tmp_path, value, source, target, expected):
    request = {"value": value, "from_unit": source, "to_unit": target}
    assert gateway(tmp_path).request("calculator", "convert_units", request).message == expected


def test_conversion_errors(tmp_path):
    gw = gateway(tmp_path)
    mismatch = gw.request("calculator", "convert_units", {"value": 1, "from_unit": "mi", "to_unit": "kg"})
    assert mismatch.message == "Failed: I can't convert miles to kilograms."
    cold = gw.request("calculator", "convert_units", {"value": -300, "from_unit": "c", "to_unit": "k"})
    assert cold.message == "Failed: That is below absolute zero."
    assert not gw.request("calculator", "convert_units", {"value": 1, "from_unit": "mi", "to_unit": "parsec"}).allowed


def test_denied_without_permission(tmp_path):
    assert not gateway(tmp_path, permissions=()).request("calculator", "calculate", {"expression": "1+1"}).allowed


@pytest.mark.parametrize("text,expected", [
    ("what is 15 times 23", ("calculator", "calculate", {"expression": "15 * 23"})),
    ("calculate 12 plus 30", ("calculator", "calculate", {"expression": "12 + 30"})),
    ("what's 5 percent of 80", ("calculator", "calculate", {"expression": "(5/100)*80"})),
    ("convert 5 miles to kilometers", ("calculator", "convert_units", {"value": 5.0, "from_unit": "mi", "to_unit": "km"})),
    ("how many kilometers are in 3 miles", ("calculator", "convert_units", {"value": 3.0, "from_unit": "mi", "to_unit": "km"})),
    ("what is 20 celsius in fahrenheit", ("calculator", "convert_units", {"value": 20.0, "from_unit": "c", "to_unit": "f"})),
    ("what is 100 degrees celsius in fahrenheit", ("calculator", "convert_units", {"value": 100.0, "from_unit": "c", "to_unit": "f"})),
    ("how many cups are in a gallon", ("calculator", "convert_units", {"value": 1.0, "from_unit": "gal", "to_unit": "cup"})),
])
def test_calculator_phrases(text, expected):
    assert find_request(ROUTE, text) == expected


@pytest.mark.parametrize("text", [
    "what is the capital of france", "what is 2000kes in zar", "what is 2000 kes in zar",
    "who is elon musk", "calculate my taxes",
])
def test_conversation_goes_to_the_assistant_instead(text):
    assert find_request(ROUTE, text) is None
