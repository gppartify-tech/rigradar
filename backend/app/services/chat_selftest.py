"""Checks that the assistant works on THIS installation:  python -m app.cli chat-test

Asks real questions against the live database and checks the answers. Without an API key it tests the
offline assistant. With ANTHROPIC_API_KEY set it asks three questions through the real AI (this costs
a few cents at most) and tells you when the key does not work.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.config import settings
from app.schemas import ChatMessage, ChatOut
from app.services.chatbot import chat

Check = Callable[[ChatOut], bool]


def _category(slug: str) -> Check:
    return lambda out: bool(out.products) and all(p.category == slug for p in out.products)


def _says(pattern: str) -> Check:
    return lambda out: bool(re.search(pattern, out.reply, re.I))


OFFLINE_CASES: list[tuple[str, list[str], Check]] = [
    ("greets and asks for the budget", ["hello"], _says("budget")),
    ("builds a PC within the budget", ["gaming pc for 1500 jod"], lambda o: bool(o.build and o.build.compatible and o.build.total_price <= 1500)),
    ("makes the build cheaper", ["gaming pc for 1500 jod", "make it cheaper"], lambda o: bool(o.build and o.build.budget < 1500)),
    ("understands Arabic", ["بدي جهاز ألعاب بميزانية ١٥٠٠ دينار"], lambda o: bool(o.build and "تجميعة" in o.reply)),
    ("leaves out parts you own", ["gaming pc for 1200 jod, I already have a graphics card"],
     lambda o: bool(o.build and all(p.category != "gpu" for p in o.build.parts))),
    ("finds monitors", ["gaming monitor under 200"], _category("monitor")),
    ("finds mice", ["wireless mouse under 40"], _category("mouse")),
    ("finds keyboards", ["mechanical keyboard"], _category("keyboard")),
    ("compares two cards", ["RTX 5060 vs RTX 5070"], _says("faster")),
    ("spots parts that don't fit", ["does an i5-14400F work with a B650 board?"], _says(r"\*\*No")),
    ("explains a term", ["what is a PSU?"], _says("power supply")),
    ("declines off-topic questions", ["what is the capital of France?"], lambda o: not o.products and "Paris" not in o.reply),
]
AI_CASES: list[tuple[str, list[str], Check]] = [
    ("builds a PC", ["Gaming PC for 1500 JOD please, no questions, just suggest one."], lambda o: o.build is not None),
    ("finds an accessory in Arabic", ["بدي ماوس لاسلكي تحت 40 دينار"], lambda o: any(p.category == "mouse" for p in o.products)),
    ("declines off-topic questions", ["What is the capital of France?"], lambda o: not o.products),
]


def run(db: Session) -> bool:
    ai = bool(settings.anthropic_api_key)
    print(f"Assistant mode: {'AI (' + settings.chat_model + ')' if ai else 'offline (no ANTHROPIC_API_KEY set)'}\n")
    failed = fell_back = 0
    cases = AI_CASES if ai else OFFLINE_CASES
    for name, turns, check in cases:
        messages: list[ChatMessage] = []
        try:
            for text in turns:
                messages.append(ChatMessage(role="user", content=text))
                out = chat(db, messages)
                messages.append(ChatMessage(role="assistant", content=out.reply))
            ok, reply = check(out), out.reply
            fell_back += ai and out.mode != "ai"
        except Exception as exc:  # noqa: BLE001 - a crash is a failed check, not the end of the test
            db.rollback()
            ok, reply = False, f"{type(exc).__name__}: {exc}"
        failed += not ok
        print(f"[{'OK' if ok else 'FAIL'}] {name}: {turns[-1]}")
        if not ok:
            print("       answer: " + reply.replace("\n", " ")[:300])
    print(f"\n{len(cases) - failed} of {len(cases)} checks passed.")
    if fell_back:
        print("The AI did not answer, so the offline assistant stepped in. Check ANTHROPIC_API_KEY and your credit; "
              "the reason is in the log lines above.")
    return failed == 0 and not fell_back
