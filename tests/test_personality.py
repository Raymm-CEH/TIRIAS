from tirias.conversation import ConversationEngine


class FakeProvider:
    available = True

    def generate(self, message, instructions):
        return "ok"


def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return ConversationEngine(provider=FakeProvider())


def write(tmp_path, text):
    folder = tmp_path / "tirias"
    folder.mkdir(exist_ok=True)
    (folder / "personality.md").write_text(text, encoding="utf-8")


def test_default_is_used_without_a_file(tmp_path, monkeypatch):
    e = engine(tmp_path, monkeypatch)
    default = e.instructions
    e._apply_personality()
    assert e.instructions == default


def test_the_file_replaces_the_default_and_edits_apply_at_once(tmp_path, monkeypatch):
    e = engine(tmp_path, monkeypatch)
    default = e.instructions
    write(tmp_path, "You are a dry-witted assistant.")
    e._apply_personality()
    assert e.instructions == "You are a dry-witted assistant."
    write(tmp_path, "Now very formal.")
    e._apply_personality()
    assert e.instructions == "Now very formal."
    (tmp_path / "tirias" / "personality.md").unlink()
    e._apply_personality()
    assert e.instructions == default


def test_empty_or_oversized_files_are_ignored(tmp_path, monkeypatch):
    e = engine(tmp_path, monkeypatch)
    default = e.instructions
    write(tmp_path, "   \n")
    e._apply_personality()
    assert e.instructions == default
    write(tmp_path, "x" * 8001)
    e._apply_personality()
    assert e.instructions == default


def test_respond_uses_the_personality(tmp_path, monkeypatch):
    seen = []

    class Recorder(FakeProvider):
        def generate(self, message, instructions):
            seen.append(instructions)
            return "ok"

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    write(tmp_path, "Be dry.")
    ConversationEngine(provider=Recorder()).respond("hello there")
    assert len(seen) == 1 and seen[0].startswith("Be dry.") and "CURRENT SITUATION" in seen[0]
