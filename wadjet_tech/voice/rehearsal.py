"""Private, turn-based trial exercise. No real appointments, recordings or calls placed."""

import asyncio
import logging
import os
import time
from dataclasses import dataclass

import httpx
from twilio.twiml.voice_response import VoiceResponse

from wadjet_tech.voice.agent import classify, is_withdrawal

GREETING = (
    "I'm Mira, Wadjet's AI. This is a practice call. Use fictional details only. "
    "May I send your replies to NVIDIA for the demo? Say yes or no."
)
MONDAY = "Can you make Monday at ten A M? Say yes or reschedule."
OFFER = "Does Wednesday at two P M work instead?"
END = "Practice ended. No booking was made."
MAX_TURNS = 7


@dataclass
class Exercise:
    expires: float
    turn: int = 1
    stage: str = "consent"
    prompt: str = GREETING
    choice: str = ""


# Single-worker deployment. Only question state survives between callbacks.
_sessions: dict[str, Exercise] = {}


def enabled() -> bool:
    return os.getenv("WADJET_TRIAL_GATHER") == "1"


def close(message: str = END) -> VoiceResponse:
    response = VoiceResponse()
    response.say(message)
    response.hangup()
    return response


def ask(sid: str, session: Exercise, origin: str) -> VoiceResponse:
    if session.turn > MAX_TURNS or len(_sessions) >= 128:
        return close()
    _sessions[sid] = session
    response = VoiceResponse()
    gather = response.gather(
        input="speech",
        action=f"{origin}/twilio/rehearse/{session.turn}",
        method="POST",
        speech_timeout="auto",
        timeout=5,
        action_on_empty_result=True,
        language="en-US",
    )
    gather.say(session.prompt)
    response.hangup()
    return response


def start(sid: str, origin: str) -> VoiceResponse:
    now = time.monotonic()
    for key in list(_sessions):
        if _sessions[key].expires <= now:
            del _sessions[key]
    if sid in _sessions:
        return close()
    return ask(sid, Exercise(now + 180), origin)


async def advance(sid: str, turn: int, speech: str, origin: str) -> VoiceResponse:
    session = _sessions.get(sid)
    if not enabled() or not session or session.turn != turn:
        return close()
    # Claim this turn before yielding. A duplicated webhook cannot advance it twice.
    del _sessions[sid]
    speech = speech.strip()
    if session.expires <= time.monotonic() or not speech or is_withdrawal(speech):
        return close()
    logging.getLogger("uvicorn.error").info(
        "Wadjet practice reply turn=%d stage=%s", turn, session.stage
    )
    session.turn += 1
    if session.stage == "consent":
        answer = " ".join(speech.lower().strip(" .,!?").replace(",", " ").split())
        if answer not in {"yes", "yes please", "i agree", "yes i agree"}:
            return close()
        session.stage, session.prompt = "attendance", MONDAY
        return ask(sid, session, origin)
    try:
        # Trial webhook fetches time out after five seconds.
        async with asyncio.timeout(3.4), httpx.AsyncClient(timeout=3) as client:
            intent = await classify(client, session.stage, session.prompt, speech)
    except (TimeoutError, httpx.HTTPError, ValueError, TypeError, IndexError, KeyError):
        return close("I couldn't process your reply. " + END)
    logging.getLogger("uvicorn.error").info("Wadjet practice classified turn=%d", turn)
    if intent == "stop":
        return close()
    if intent == "concern":
        return close("A clinician would need to review that. No message was sent. " + END)
    if intent == "reception":
        return close("A receptionist would help find another time. " + END)
    if intent == "reconsider":
        session.choice = ""
        session.stage, session.prompt = "attendance", MONDAY
    elif intent == "reschedule":
        session.stage, session.prompt = "slot", OFFER
    elif intent in {"confirm", "take_slot"}:
        session.choice = "Monday at ten A M" if intent == "confirm" else "Wednesday at two P M"
        session.stage = "changes"
        session.prompt = (
            f"You chose {session.choice}. Any changes or concerns? "
            "Say go back to change the time or no changes to finish."
        )
    elif intent == "no_changes" and session.choice:
        return close(f"Your practice choice is {session.choice}. No real booking was made.")
    return ask(sid, session, origin)
