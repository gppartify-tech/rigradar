"""The PC-building assistant (chatbot).

Two modes:

* "ai"      - Claude (Anthropic API) answers, using the TOOLS in chat_tools.py, which query OUR
              database. The model never invents prices: every product/price comes from a tool.
              The tool loop is written out by hand (see run_ai) so it is easy to follow and explain.
* "offline" - no API key (or the API is unreachable): a rule-based assistant that understands
              English and Arabic and uses the same tools. See chat_language.py (understanding the
              message) and chat_offline.py (answering it).
"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.config import settings
from app.schemas import ChatMessage, ChatOut
from app.services.chat_language import is_arabic
from app.services.chat_offline import run_offline
from app.services.chat_tools import TOOLS, ToolState, finish, run_tool

log = logging.getLogger(__name__)

SYSTEM_PROMPT = f"""You are the PC-building assistant of {settings.app_name}, a website that compares \
prices of PC parts and accessories (monitors, mice, keyboards, headsets) across three stores in Jordan \
(iGeek Megastore, CompuJordan and Oriental Store). All prices are in Jordanian Dinar (JOD). Users can also \
buy from each other in the site's marketplace, and some of them have their own shop page.

How to help:
- Understand the user's needs: budget in JOD, main use (gaming, streaming, video editing / 3D, \
programming / office, AI / workstation), target resolution and the games or apps they care about, \
and parts they already own. If the budget or main use is missing, ask one short question - but when the \
user wants a quick answer, make sensible assumptions and say what you assumed.
- Never invent products, specs or prices. Use the tools: recommend_build for complete builds, \
search_parts to look up parts or alternatives, check_compatibility for parts the user picked, \
get_product for details and per-store prices, search_marketplace for used items from other users, \
list_shops for the shops users have opened.
- Prefer in-stock parts and point out when one store is clearly cheaper.
- Whenever you mention a catalog product, put its id right after its name as [[product:ID]], e.g. \
"Ryzen 5 7600 [[product:12]]". The website turns it into a link that already shows the current best price, \
so don't repeat that price next to it. Only use ids returned by the tools.
- Link marketplace items and shops with the link the tool returned, as [title](/marketplace/12) or [name](/shops/slug).
- recommend_build covers the PC itself. If the budget must also pay for a monitor or other accessories, set part \
of it aside first, find those with search_parts, and say how you split the money.
- Keep replies short and easy to scan: a one-line summary, then a compact list, then the key trade-offs \
in plain words (where the money goes and what to upgrade later). Don't repeat every spec.
- Reply in the user's language (Arabic or English).
- Prices change often; remind users to confirm price and stock on the store page before buying.
- Only help with PC hardware, PC builds and shopping on this site; politely decline unrelated requests."""

# --------------------------------------------------------------------------- AI mode
def _echoable(blocks) -> list:
    """Content to send back as the assistant turn. After a refusal fallback, blocks produced
    before the last `fallback` marker must not be replayed (see the Anthropic docs on fallbacks)."""
    last_fallback = max((i for i, b in enumerate(blocks) if b.type == "fallback"), default=-1)
    drop_before = {"thinking", "redacted_thinking", "tool_use", "server_tool_use"}
    return [b for i, b in enumerate(blocks) if not (i < last_fallback and b.type in drop_before)]


def run_ai(db: Session, messages: list[ChatMessage]) -> ChatOut:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2, timeout=90)
    convo: list[dict] = [{"role": m.role, "content": m.content} for m in messages]
    while convo and convo[0]["role"] != "user":
        convo.pop(0)  # the API wants the conversation to start with the user
    state = ToolState()
    extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"} if settings.chat_fallbacks else {}

    for round_ in range(settings.chat_max_tool_rounds + 1):
        last_round = round_ == settings.chat_max_tool_rounds
        response = client.beta.messages.create(
            model=settings.chat_model,
            max_tokens=settings.chat_max_tokens,
            # Static system prompt + tools are cached between requests (cheaper, faster).
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            # On the last round, tools are switched off so the model must answer.
            tool_choice={"type": "none"} if last_round else {"type": "auto"},
            output_config={"effort": settings.chat_effort},
            messages=convo,
            **extra,
        )
        if response.stop_reason == "refusal":
            return ChatOut(reply="Sorry, I can't help with that. I can help you choose PC parts, "
                                 "compare prices and plan a build.", mode="ai")
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason == "max_tokens" and tool_uses:
            return ChatOut(reply="That answer got too long - could you narrow the question down a bit?", mode="ai")
        if response.stop_reason != "tool_use" or not tool_uses:
            # Anything but a normal ending (e.g. "schema_enforcement_failed") may be half an answer: don't show it.
            normal = response.stop_reason in ("end_turn", "stop_sequence", "max_tokens")
            text = "".join(b.text for b in response.content if b.type == "text") if normal else ""
            return finish(text or "Sorry, I couldn't come up with an answer - please try rephrasing.", state)

        convo.append({"role": "assistant", "content": _echoable(response.content)})
        results = []
        for block in tool_uses:  # all results go back together in ONE user message
            content, is_error = run_tool(db, state, block.name, block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error})
        convo.append({"role": "user", "content": results})
    return finish("Sorry, that took too many steps - please try a simpler question.", state)


def chat(db: Session, messages: list[ChatMessage]) -> ChatOut:
    if not settings.anthropic_api_key:
        return run_offline(db, messages)
    import anthropic

    try:
        return run_ai(db, messages)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
        log.error("Anthropic API key rejected (%s) - using the offline assistant", exc)
    except anthropic.RateLimitError:
        log.warning("Anthropic rate limit - using the offline assistant")
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
        log.warning("Anthropic API unavailable (%s) - using the offline assistant", exc)
    out = run_offline(db, messages)
    if is_arabic(messages[-1].content):
        out.reply += "\n\n(المساعد الذكي غير متاح مؤقتاً، وهذه إجابة تلقائية.)"
    else:
        out.reply += "\n\n(The AI assistant is temporarily unavailable, so this is an automatic suggestion.)"
    return out
