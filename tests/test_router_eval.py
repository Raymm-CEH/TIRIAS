import json

import pytest

from tirias import router_eval
from tirias.intent import INTENTS, parse_intent_reply
from tirias.router_eval import CASES, apply_question_filter, evaluate, judge, summarize


def proposal(name, args=None):
    return parse_intent_reply(json.dumps({"intent": name, "args": args or {}}))


class FakeRouter:
    def __init__(self, table):
        self.table = table

    def propose(self, text):
        return self.table.get(text)


def test_dataset_is_sound():
    names = {expected for _t, expected, _e in CASES if expected}
    assert names <= set(INTENTS)
    assert sum(1 for _t, e, _x in CASES if e) >= 40
    assert sum(1 for _t, e, _x in CASES if e is None) >= 15
    assert len({t for t, _e, _x in CASES}) == len(CASES)


@pytest.mark.parametrize("expected,expect,got,verdict", [
    ("volume_change", "+", proposal("volume_change", {"delta": 10}), "ok"),
    ("volume_change", "+", proposal("volume_change", {"delta": -10}), "wrong"),
    ("volume_change", "-", proposal("volume_change", {"delta": -10}), "ok"),
    ("battery", None, proposal("battery"), "ok"),
    ("battery", None, proposal("disk"), "wrong"),
    ("battery", None, None, "missed"),
    (None, None, None, "ok"),
    (None, None, proposal("battery"), "false_trigger"),
    ("open_app", "browser", proposal("open_app", {"app": "browser"}), "ok"),
    ("open_app", "browser", proposal("open_app", {"app": "terminal"}), "wrong"),
    ("switch_window", "firefox", proposal("switch_window", {"name": "Firefox"}), "ok"),
    ("switch_window", "firefox", proposal("switch_window", {"name": "mousepad"}), "wrong"),
])
def test_judge(expected, expect, got, verdict):
    assert judge(expected, expect, got) == verdict


def test_evaluate_and_summarize():
    cases = [("a", "battery", None), ("b", None, None), ("c", "disk", None)]
    router = FakeRouter({"a": proposal("battery"), "b": proposal("battery")})
    ticks = iter([0, 1, 1, 3, 3, 4])
    outcomes = evaluate(router, cases, clock=lambda: next(ticks))
    assert [o.verdict for o in outcomes] == ["ok", "false_trigger", "missed"]
    stats = summarize(outcomes)
    assert (stats["actions"], stats["action_ok"], stats["missed"], stats["wrong"]) == (2, 1, 1, 0)
    assert (stats["chats"], stats["false_triggers"]) == (1, 1)
    assert stats["median"] == 1.5 and stats["p90"] == 2


def test_summarize_handles_a_single_outcome_and_none():
    outcomes = evaluate(FakeRouter({}), [("a", None, None)], clock=iter(range(10)).__next__)
    assert summarize(outcomes)["median"] == 1
    assert summarize([])["median"] == 0.0


def test_questions_never_reach_the_model_end_to_end(monkeypatch):
    monkeypatch.setattr(router_eval, "looks_like_question", lambda text: text.startswith("how"))
    cases = [("how much juice is left", "battery", None), ("is my laptop about to die", "battery", None)]
    router = FakeRouter({text: proposal("battery") for text, _e, _x in cases})
    outcomes = evaluate(router, cases, clock=iter(range(100)).__next__)
    assert [o.verdict for o in outcomes] == ["ok", "ok"]
    filtered = apply_question_filter(outcomes)
    assert [o.verdict for o in filtered] == ["missed", "ok"]
    assert filtered[0].got is None
