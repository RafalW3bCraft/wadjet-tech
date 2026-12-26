from unittest.mock import AsyncMock

import httpx
import pytest

from wadjet_tech.voice import question


@pytest.mark.parametrize(
    ("turns", "outcome"),
    [
        (["no"], "declined"),
        (["maybe", "no thanks"], "declined"),
        (["yes", "yes", "stop calling me"], "declined"),
        (["yes", "no", "please hang up"], "declined"),
        (["yes", "yes", "yes"], "yes"),
        (["yes", "no", "yes"], "no"),
        (["yes", "yes"], "unconfirmed"),
        (["unclear"] * 7, "unconfirmed"),
    ],
)
async def test_conversation_local_turns(monkeypatch, turns, outcome):
    classify = AsyncMock(side_effect=AssertionError("Model must not be called"))
    monkeypatch.setattr(question, "interpret", classify)
    socket = AsyncMock()
    socket.receive_json.side_effect = [
        {"type": "prompt", "last": False, "voicePrompt": "yes"},
        {"type": "interrupt"},
        *[{"type": "prompt", "last": True, "voicePrompt": t} for t in turns],
        {"type": "error"},
    ]
    assert await question.converse(socket, "Does noon work?") == outcome
    classify.assert_not_called()


async def test_outage_never_confirms_an_answer(monkeypatch):
    monkeypatch.setattr(question, "interpret", AsyncMock(side_effect=httpx.ReadTimeout("offline")))
    socket = AsyncMock()
    socket.receive_json.side_effect = [
        {"type": "prompt", "last": True, "voicePrompt": t} for t in ["yes", "That suits me"]
    ]
    assert await question.converse(socket, "Does noon work?") == "unconfirmed"
