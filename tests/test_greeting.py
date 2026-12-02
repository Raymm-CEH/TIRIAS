import pytest

from wake_listener import greeting_text


@pytest.mark.parametrize("hour,part", [
    (0, "morning"), (11, "morning"), (12, "afternoon"), (17, "afternoon"), (18, "evening"), (23, "evening"),
])
def test_greeting_fits_the_time_of_day(hour, part):
    assert greeting_text(hour) == f"Good {part}, sir. TIRIAS is at your service."
