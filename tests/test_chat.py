from tirias import alive


def test_questions_keep_the_chat_open():
    assert alive.is_chat("what is a hash table", "A structure.")
    assert alive.is_chat("why is the sky blue", "")
    assert alive.is_chat("I had a rough day", "Shall I put on some music?")


def test_commands_and_short_things_do_not():
    assert not alive.is_chat("open my browser", "Opening.")
    assert not alive.is_chat("set volume to forty", "Done.")
    assert not alive.is_chat("what time is it and set a timer", "ok")
    assert not alive.is_chat("thanks", "My pleasure")
    assert not alive.is_chat("", "x")
