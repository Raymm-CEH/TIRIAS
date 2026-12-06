import pytest

from tirias.memory import LocalMemory
from tirias.memory_context import facts_for, install_memory_context, only_local


class OllamaProvider:
    available = True


class OpenAIProvider:
    available = True


class Chain:
    available = True

    def __init__(self, *providers):
        self.providers = list(providers)


class ConversationEngine:
    def __init__(self, provider):
        self.provider = provider
        self.calls = []

    def respond(self, message, context=""):
        self.calls.append((message, context))
        return "ok"


@pytest.fixture
def memory(tmp_path):
    store = LocalMemory(tmp_path / "m.sqlite3")
    store.remember("meeting time", "three")
    store.remember("dog's name", "Rex")
    return store


def test_matching_facts_are_found(memory):
    text = facts_for(memory, "what should I wear to my meeting time")
    assert text.startswith("Things the user asked you to remember")
    assert "- meeting time: three" in text and "Rex" not in text


def test_no_match_means_no_facts(memory):
    assert facts_for(memory, "tell me about volcanoes") == ""
    assert facts_for(LocalMemory(memory.database_path.parent / "empty.sqlite3"), "my meeting time") == ""


def test_about_me_lists_what_is_saved(memory):
    text = facts_for(memory, "what do you know about me")
    assert "- dog's name: Rex" in text and "- meeting time: three" in text


def test_secrets_are_never_included(memory):
    memory.remember("bank note", "the pin is 4321")
    assert facts_for(memory, "tell me about my bank note") == ""


def test_long_values_and_counts_are_capped(memory):
    memory.remember("notes", "x" * 300)
    text = facts_for(memory, "show my notes")
    assert "x" * 200 in text and "x" * 201 not in text
    for number in range(1, 7):
        memory.remember(f"k{number}", "v")
    assert facts_for(memory, "k1 k2 k3 k4 k5 k6").count("\n- ") == 4


def test_only_local_providers_count_as_private():
    assert only_local(ConversationEngine(OllamaProvider()))
    assert not only_local(ConversationEngine(Chain(OllamaProvider(), OpenAIProvider())))
    unconfigured = OpenAIProvider()
    unconfigured.available = False
    assert only_local(ConversationEngine(Chain(OllamaProvider(), unconfigured)))


def test_facts_are_added_to_the_chat_context(memory):
    engine = ConversationEngine(OllamaProvider())
    assert install_memory_context(engine, lambda: memory) is True
    engine.respond("I'm nervous about my meeting time", context="older chat")
    context = engine.calls[0][1]
    assert "- meeting time: three" in context and context.endswith("older chat")
    engine.respond("I'm nervous about my meeting time", "older again")
    assert "- meeting time: three" in engine.calls[1][1] and engine.calls[1][1].endswith("older again")


def test_unrelated_messages_pass_through_untouched(memory):
    engine = ConversationEngine(OllamaProvider())
    install_memory_context(engine, lambda: memory)
    engine.respond("hello there")
    assert engine.calls == [("hello there", "")]


def test_a_cloud_model_blocks_memory(memory):
    engine = ConversationEngine(Chain(OllamaProvider(), OpenAIProvider()))
    install_memory_context(engine, lambda: memory)
    engine.respond("I'm nervous about my meeting time")
    assert engine.calls[0][1] == ""


def test_the_switch_turns_it_off(memory, monkeypatch):
    monkeypatch.setenv("TIRIAS_MEMORY_IN_CHAT", "0")
    engine = ConversationEngine(OllamaProvider())
    install_memory_context(engine, lambda: memory)
    engine.respond("I'm nervous about my meeting time")
    assert engine.calls[0][1] == ""


def test_memory_errors_never_break_chat():
    engine = ConversationEngine(OllamaProvider())

    def broken():
        raise RuntimeError("database locked")

    install_memory_context(engine, broken)
    assert engine.respond("my meeting time") == "ok"


def test_other_objects_are_left_alone(memory):
    class Other:
        def respond(self, message, context=""):
            return "other"

    other = Other()
    assert install_memory_context(other, lambda: memory) is False
    assert "respond" not in vars(other)
    assert install_memory_context(None, lambda: memory) is False


def test_installing_twice_does_nothing(memory):
    engine = ConversationEngine(OllamaProvider())
    assert install_memory_context(engine, lambda: memory) is True
    assert install_memory_context(engine, lambda: memory) is False
