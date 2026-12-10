class Stub:
    seen = None

    def generate(self, message, instructions):
        self.seen = instructions
        return "ok"


def test_conversation_gets_the_situation(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    from tirias.conversation import ConversationEngine
    stub = Stub()
    ConversationEngine(provider=stub).respond("ugh this is so slow")
    assert "CURRENT SITUATION" in stub.seen and "annoyed" in stub.seen
