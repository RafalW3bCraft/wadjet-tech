"""Read-only Twilio checks for the owner and public demo line."""

import logging
import os
import re
import threading
import time

import httpx
from fastapi import HTTPException

from wadjet_tech.voice import rehearsal
from wadjet_tech.voice.config import configured, credential


def inspect_voice(*, include_callers=True):
    try:
        sid = credential("TWILIO_ACCOUNT_SID")
        auth = (sid, credential("TWILIO_AUTH_TOKEN"))
        sender = credential("TWILIO_PHONE_NUMBER")
    except ValueError:
        raise HTTPException(503, "Configure the Twilio number and account first.") from None
    if not re.fullmatch(r"AC[0-9a-fA-F]{32}", sid) or not re.fullmatch(r"\+[1-9]\d{7,14}", sender):
        raise HTTPException(503, "Check the Twilio number and account format.")
    base = f"https://api.twilio.com/2010-04-01/Accounts/{sid}"

    def get(path, **params):
        try:
            r = httpx.get(base + path, auth=auth, params=params, timeout=5)
            data = r.raise_for_status().json()
            if isinstance(data, dict):
                return data
        except (httpx.HTTPError, ValueError):
            pass
        return {}

    account = get(".json")
    plan = account.get("type")
    active = account.get("status") == "active"
    if not active or plan not in ("Trial", "Full"):
        raise HTTPException(503, "Could not confirm an active Twilio account. Check the Console.")
    numbers = get("/IncomingPhoneNumbers.json", PhoneNumber=sender)
    ids = get("/OutgoingCallerIds.json", PageSize=1000) if include_callers else {}
    origin = os.getenv("TWILIO_PUBLIC_ORIGIN", "").rstrip("/")
    hook = "unknown"
    voice = False
    for line in numbers.get("incoming_phone_numbers") or []:
        if not isinstance(line, dict) or line.get("phone_number") != sender:
            continue
        voice = (line.get("capabilities") or {}).get("voice") is True
        matches = (
            origin.startswith("https://")
            and line.get("voice_url") == origin + "/twilio/voice"
            and line.get("voice_method") == "POST"
            and not line.get("voice_application_sid")
            and not line.get("trunk_sid")
        )
        hook = "matched" if matches else "mismatch"
    verified = {
        item["phone_number"]
        for item in ids.get("outgoing_caller_ids") or []
        if isinstance(item, dict) and isinstance(item.get("phone_number"), str)
    }
    return {
        "plan": plan,
        "webhook": hook,
        "lookup": isinstance(ids.get("outgoing_caller_ids"), list),
        "demo": sender == os.getenv("WADJET_DEMO_NUMBER") or auto_line(sender),
        "voice": voice,
        "model": configured(os.getenv("NVIDIA_API_KEY")),
    }, verified


def auto_line(sender: str) -> bool:
    """Publish the provisioned line only with explicit operator opt-in and a suffix pin."""
    return bool(
        re.fullmatch(r"\+[1-9][0-9]{7,14}", sender)
        and os.getenv("WADJET_DEMO_NUMBER") == "auto:" + sender[-4:]
    )


_line_lock = threading.Lock()
_cached_line = (0.0, "", "unavailable")


def public_line():
    """Bound REST traffic across visitors. Never fetch caller IDs for the public page."""
    global _cached_line
    sender = os.getenv("TWILIO_PHONE_NUMBER", "")
    if not auto_line(sender) or not configured(os.getenv("NVIDIA_API_KEY")):
        return {"status": "unavailable"}
    with _line_lock:
        until, pinned, status = _cached_line
        if time.monotonic() >= until or sender != pinned:
            status = "unavailable"
            try:
                check, _ = inspect_voice(include_callers=False)
                if check["plan"] == "Trial" and check["webhook"] == "matched" and check["voice"]:
                    status = "trial"
                elif (
                    check["plan"] == "Full"
                    and check["webhook"] == "matched"
                    and check["model"]
                    and check["voice"]
                    and check["demo"]
                ):
                    status = "configured"
                logging.getLogger("uvicorn.error").info(
                    "Wadjet phone check plan=%s webhook=%s voice=%s status=%s",
                    check["plan"],
                    check["webhook"],
                    check["voice"],
                    status,
                )
            except HTTPException:
                logging.getLogger("uvicorn.error").warning("Wadjet phone check unavailable")
            _cached_line = (time.monotonic() + 120, sender, status)
    if rehearsal.enabled() and status in {"configured", "trial"}:
        return {"status": "rehearsal"}
    if status == "configured":
        return {"status": status, "number": sender}
    return {"status": status}
