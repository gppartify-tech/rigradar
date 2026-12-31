"""The offline assistant: answers without any AI service, in English and Arabic.

How it works, in three steps:
1. chat_language.read_message() finds the parts, models, money and purpose in a message.
2. understand() decides what the user wants (their "intent"). It is run over the whole conversation,
   oldest message first, so "make it cheaper" or "what about 1200?" still know what "it" is.
3. The matching answer_... method looks the facts up in our database and writes the reply.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.constants import ACCESSORY_SLUGS, CATEGORIES, PART_SLUGS
from app.data.specs_db import CPUS, GPUS
from app.models import Product, Store
from app.schemas import ChatMessage, ChatOut
from app.services.chat_knowledge import AR_CATEGORY, AR_FOR_USE, COMPARISONS, FAQ, GLOSSARY
from app.services.chat_language import (
    Message,
    Model,
    Money,
    find_brand,
    find_build_brands,
    find_filters,
    read_message,
)
from app.services.chat_tools import (
    PRODUCT_REF,
    ToolState,
    finish,
    tool_list_shops,
    tool_recommend_build,
    tool_search_marketplace,
)
from app.services.compatibility import BASE_SYSTEM_WATTS, recommended_psu_watts
from app.services.recommender import EFFICIENCY_RANK, REPUTABLE_PSU_BRANDS

# --------------------------------------------------------------------------- cue words
THANKS = r"\bthank|\bthx\b|\bty\b|appreciate|\bgreat\b|\bperfect\b|\bawesome\b|\bnice\b|شكرا|مشكور|يسلمو|تسلم|يعطيك العافيه|ممتاز|رايع"
BYE = r"\bbye\b|good ?night|see you|مع السلامه|باي\b|تصبح"
GREETING = r"^(?:hi+|hey+|hello+|yo|good (?:morning|evening|afternoon)|sup|مرحبا|اهلا|هلا|هاي|السلام عليكم|سلام|صباح الخير|مساء الخير|كيفك)\b"
HELP = r"what can you do|who are you|are you (?:chatgpt|gpt|claude|gemini)|how (?:do|does) (?:you|this) work|how can you help|\bhelp me\b$|^help$|are you (?:a )?(?:bot|ai|human|real)|شو بتعمل|مين انت|من انت|كيف بتساعد|ساعدني$|ماذا تستطيع"
COMPARE = r"\bvs\.?\b|versus|compar|\bor\b|differen|better|worth it over|instead of|\bbetween\b|مقارن|قارن|الفرق|\bام\b|\bاو\b|\bولا\b|احسن|افضل"
COMPAT = r"compatib|\bworks? (?:with|together|on|in)\b|\bfits?\b|\bsupports?\b|\bgo(?:es)? with\b|\bpair(?:ed|s)? with\b|\bmatch(?:es)?\b|bottleneck|متوافق|توافق|يركب|بركب|تركب|بتركب|يشتغل|بشتغل|تشتغل|بيشتغل|يدعم|بدعم"
WHICH = r"\b(?:what|which|recommend|need|best|cheap\w*|suggest|show|find|good|get)\b|\bشو\b|\bايش\b|\bاي\b|افضل|احسن|ارخص|اقترح|بدي|اريد|محتاج"
RATE = r"good (?:for|enough)|\benough\b|\bcan (?:it|the|a|an|i|my)\b|\bruns?\b|\bhandle|worth|\bgood\b|يشغل|بشغل|كافي|بكفي|تكفي|مناسب|منيح|بيستاهل|يستاهل|كويس"
PRICE = r"how much|\bprices?\b|\bcosts?\b|\bavailab|in stock|where (?:can|to|do)|\bbuy\b|بكم|قديش|سعر|اسعار|متوفر|موجود|وين"
LIST = r"\b(?:show|list|find|see|give me|options?|search|browse|recommend|suggest|which|what)\b|فرجيني|اعرض|اعطيني|ورجيني|خيارات|\bشو\b"
SWAP = r"\b(?:use|swap|change|replace|switch|instead|make|put|with|prefer|go for|only|what about|how about|and)\b|بدل|غير|حط|خلي|استخدم|\bمع\b|بدون|شو عن"
ADD = r"\b(?:add|include|also|plus|with|and|need|too)\b|ضيف|زيد|\bمع\b|كمان|ايضا"
CHEAPER = r"cheap(?:er)?\b|less expensive|lower (?:the )?(?:price|budget)|too (?:expensive|much|high)|reduce|save money|ارخص|غالي|اقل سعر|نزل السعر|وفر"
BETTER = r"\bbetter\b|stronger|faster|more powerful|higher.?end|\bupgrade it\b|اقوي|احسن|افضل|اسرع"
CHEAPEST = r"cheap\w*|lowest|least expensive|\bbudget (?!is|of|\d)|affordable|ارخص|رخيص"
BEST = r"\bbest\b|\bfastest\b|\btop\b|strongest|most powerful|high.?end|\bgreatest\b|افضل|احسن|اقوي|اسرع"
WHAT_IS = r"\bwhat(?:'?s| is| are| does| do)?\b|\bmeans?\b|meaning|explain|define|\bشو\b|ما هو|ما هي|ماذا|\bايش\b|معني|اشرح|يعني"
WHY = r"\bwhy\b|explain|reason|ليش|لماذا|اشرح|شو السبب"
USED = r"\bused\b|second.?hand|pre.?owned|\bmarketplace\b|مستعمل|سوق"
SELL = r"\b(?:sell|selling) (?:my|a|an|some|used|old|stuff|parts|on|here|it)|how (?:do|can|to) (?:i )?sell|\bابيع|\bبدي ابيع|كيف ابيع|عرض للبيع"
SHOP = r"(?<!to )\bshops?\b(?! for| around)|دكان|متجري|افتح متجر|انشاء متجر|متاجر المستخدمين|محلات المستخدمين"
OPEN_SHOP = r"(?:open|create|make|start|have|add|upload|set up|register|own).{0,20}\bshops?\b|متجري|افتح متجر|انشاء متجر|اعمل متجر"
STORES = r"\bstores?\b|متاجر|محلات|المتجر|المحل\b"
ALERT = r"\balerts?\b|\bnotif|\btrack|wish ?list|price drops?|(?:let me know|tell me|remind me) when|نبه|اشعار|تنبيه|المفضله|خبرني لما"
ACK = r"^(?:ok(?:ay)?|k|cool|good|fine|yes|yeah|yep|yup|sure|no|nope|nah|تمام|طيب|اوكي|ماشي|نعم|اه|ايوه|لا|حلو)[ .!]*$"
UNSURE = r"don'?t know|not sure|no idea|confus|where (?:do|should|to) (?:i )?start|beginner|help me (?:choose|pick|decide)|مش عارف|ما بعرف|محتار|ساعدني اختار"
PICK = r"\bwhich (?:one|of|is|should)|(?:do|would) you (?:recommend|pick|choose|suggest)|your pick|best one|\bwhich\?*$|اي واحد|شو بتنصح|بتنصحني|ايهم|انو احسن|اي احسن"
IT = r"\b(?:it|this|that|they|these|first one|top one)\b|\bهو\b|هاد|هذا|هاي|بيشغل|بشغل"
NOT_SOLD = (r"\b(laptops?|notebooks?|macbooks?|phones?|iphones?|smartphones?|tablets?|ipads?|ps[45]|playstations?|xbox|consoles?|nintendo|"
            r"mouse ?(?:pads?|mats?)|web ?cams?|cameras?|printers?|speakers?|micro?phones?|mics?|routers?|modems?|chairs?|desks?|tvs?|"
            r"controllers?|gamepads?|ups|cables?|adapters?|flash drives?|smart ?watch(?:es)?|airpods)\b|(لابتوب|موبايل|تلفون|ايفون|تابلت|بلايستيشن|"
            r"اكس بوكس|ماوس ?باد|كاميرا|طابعه|سبيكر|مايك|راوتر|كرسي|طاوله|تلفزيون)")
UPGRADE = r"upgrad|ترقيه|ارقي|اطور|طور جهازي|تطوير"
WISH = r"\brgb\b|\bquiet|\bsilent|\bwhite\b|\bblack\b|\bpink\b|\bsmall|\bcompact|\bmini\b|\bitx\b|\bpretty|\baesthetic|ابيض|اسود|زهري|هادي|صغير"
WATTS = r"\bwatts?\b|\d{3,4} ?w\b|\bwattage\b|واط"
# A question about money for the two things we just compared ("which one is cheaper?", "فرق السعر").
PAIR_PRICE = r"cheap|\bprices?\b|\bcosts?\b|how much|\bafford|ارخص|رخيص|اوفر|سعر|قديش|بكم"
BOTH = r"\bboth\b|\btwo\b|\bthem\b|\beach\b|\bwhich\b|اثنين|تنين|بينهم|بينهما|ايهم|واحد"
RESET = r"start over|new (?:build|chat|one)|forget (?:it|that)|من جديد|ابدا من جديد"

USE_LABEL = {"gaming": "gaming", "streaming": "gaming and streaming", "creator": "video editing and design",
             "workstation": "AI / 3D workstation", "office": "study and office"}
# How strong a graphics card (performance index, RTX 5090 = 100) should be for each resolution.
SCORE_FOR = {"1080p": 20, "1440p": 33, "4k": 55}
# Share of a full-setup budget that goes to the things around the PC.
EXTRA_SHARE = {"monitor": .14, "keyboard": .025, "mouse": .02, "headset": .025}
RES_POINTS = {"4K": 40, "5K": 45, "6K": 48, "3440x1440": 34, "5120x1440": 44, "QHD": 26, "2560x1080": 14, "Full HD": 8, "HD": 0}


@dataclass
class Context:
    """What we know from the conversation so far."""

    topic: str = ""  # "" | "ask" (we asked for the budget / use) | "build" | "parts"
    budget: float | None = None
    use_case: str | None = None
    resolution: str | None = None
    cpu_brand: str | None = None
    gpu_brand: str | None = None
    gpu_model: Model | None = None
    cpu_model: Model | None = None
    owned: list[str] = field(default_factory=list)
    extras: list[str] = field(default_factory=list)
    last_total: float | None = None  # of the build we showed
    change: str = ""  # what the last message changed: "cheaper" | "better" | ""
    # topic "parts"
    categories: list[str] = field(default_factory=list)
    filters: dict[str, dict] = field(default_factory=dict)
    money: Money = field(default_factory=Money)
    mode: str = ""  # cheapest | best | ""
    models: list[Model] = field(default_factory=list)
    pair: list[Model] = field(default_factory=list)  # what we just compared, so "which is cheaper?" knows
    shown: list[int] = field(default_factory=list)  # product ids in our last reply


# --------------------------------------------------------------------------- step 2: what do they want?
def understand(ctx: Context, m: Message) -> str:
    """Updates the context with one user message and returns the intent."""
    ctx.change = ""
    named = _same_kind(m.models)
    pair = named if len(named) >= 2 else ctx.pair
    if pair and _asks_pair_price(m, pair):
        ctx.pair = pair
        return "pair_price"
    # "which one should I get?" right after a comparison is still about those two
    if ctx.pair and not m.specific and m.has(PICK + "|" + BEST + "|" + BETTER + "|اثنين|تنين"):
        return "compare"
    intent = _understand(ctx, m)
    if intent == "compare":
        ctx.pair = named
    elif intent not in ("ack", "thanks"):
        ctx.pair = []
    return intent


def _same_kind(models: list[Model]) -> list[Model]:
    """The graphics cards in a message if it names two or more, otherwise the processors."""
    gpus = [x for x in models if x.kind == "gpu"]
    return (gpus if len(gpus) >= 2 else [x for x in models if x.kind == "cpu"])[:3]


def _asks_pair_price(m: Message, pair: list[Model]) -> bool:
    if not m.has(PAIR_PRICE) or m.money or m.wants_pc or m.owned:
        return False
    if m.has(r"for the money|value|مقابل|\bmake\b|خلي|نزل"):  # "best for the money", "make it cheaper"
        return False
    if any(x not in pair for x in m.models):
        return False
    # "cheapest graphics card" is a new search; "which card is cheaper" is about the two
    return not m.categories or m.has(BOTH)


def _understand(ctx: Context, m: Message) -> str:
    t = m.text
    gpus = [x for x in m.models if x.kind == "gpu"]
    cpus = [x for x in m.models if x.kind == "cpu"]
    if m.has(RESET):
        ctx.__init__()
        if not m.specific or m.words <= 4:
            ctx.topic = "ask"
            return "ask"
    if not m.specific and m.words <= 8:
        if m.has(HELP):
            return "help"
        if m.has(GREETING):
            return "greeting"
        if m.has(THANKS) and not m.has(BETTER):
            return "thanks"
        if m.has(BYE):
            return "bye"
    if m.has(HELP) and not m.money:
        return "help"
    if m.has(ALERT):
        return "alerts"
    if m.has(OPEN_SHOP):
        return "open_shop"
    if m.has(SELL):
        return "sell"
    if m.has(ACK):
        return "ack"
    if any(re.search(p, t) for p, _, _ in FAQ) and not m.money:
        return "faq"
    if m.has(NOT_SOLD) and not m.parts and not m.models and not find_comparison(m) and not (m.wants_pc and not m.has("laptop|لابتوب")):
        return "not_sold"
    if m.has(UNSURE) and not m.parts and not m.models and not m.money:
        ctx.use_case, ctx.topic = m.use_case or ctx.use_case, "ask"
        return "ask"
    if m.has(SHOP):
        return "shops"
    if m.has(USED):
        if m.categories:
            ctx.categories = m.categories[:1]
        return "used"

    planning = m.wants_pc and bool(m.money or re.search(r"\b(?:build|make|want|need)\b|بدي|اريد|محتاج|جمع", t))
    if not planning:
        same_kind = gpus if len(gpus) >= 2 else cpus
        if len(same_kind) >= 2 and not (ctx.topic == "build" and m.has(r"\breplace\b|\bswap\b|بدل")):
            return "compare"
        if ctx.shown and not m.models and not m.categories and not m.money:
            if ctx.topic == "parts" and m.has(PICK):
                return "pick"
            if m.has(IT) and m.has(RATE) and (m.resolution or m.use_case):
                return "about_build" if ctx.topic == "build" else "rate_shown"
        if len(m.models) < 2 and find_comparison(m) and not (ctx.topic == "build" and m.has(r"instead|\buse\b|switch|swap|change|بدل|غير")):
            return "concept"
        if (gpus or cpus) and ("psu" in m.categories or m.has(WATTS)):
            return "psu_size"
        if ctx.topic == "build" and not m.models and m.has(WATTS + r"|\bpower\b") and not m.has(LIST + "|" + CHEAPER):
            return "about_build"
        if m.has(COMPAT) and m.models:
            wanted = [c for c in m.categories if c not in {x.kind for x in m.models} and c in PART_SLUGS]
            if not (wanted and m.has(WHICH)):
                return "compat"
            ctx.topic, ctx.categories, ctx.models, ctx.mode, ctx.money = "parts", wanted[:1], m.models, "fit", m.money
            ctx.filters = {wanted[0]: find_filters(t, wanted[0])}
            return "parts"
        if ctx.topic == "build" and not m.models and m.has(COMPAT):
            return "about_build"
        if m.has(WHAT_IS) and not m.models and not m.money and find_term(m) and not m.has(BEST + "|" + PRICE + r"|recommend|should|cheap|بدي"):
            return "glossary"
        if m.has(STORES) and not m.categories and not m.models and not m.money:
            return "stores"
        if m.has(UPGRADE) and ctx.topic != "build":
            ctx.categories = [c for c in m.categories if c in ("gpu", "cpu")][:1]
            ctx.money, ctx.models = m.money, (gpus or cpus)[:1]
            if ctx.models:
                ctx.topic, ctx.filters, ctx.mode = "parts", {}, ""
                return "upgrade"
            if not m.categories:
                return "ask_upgrade"
        if len(m.models) == 1 and (gpus or cpus) and not m.owned and not m.has(PRICE) and not m.money and not (
                {c for c in m.categories if c != m.models[0].kind}) and (m.has(RATE) or m.resolution):
            ctx.topic, ctx.categories, ctx.models, ctx.mode = "parts", [m.models[0].kind], m.models, ""
            ctx.money, ctx.filters = Money(), {}
            return "rate"

    in_build = ctx.topic in ("build", "ask")
    if m.wants_pc or (in_build and _refines_build(m)) or (ctx.topic != "parts" and not m.categories and not m.models
                                                          and (m.money or m.use_case or m.resolution)):
        return _plan_build(ctx, m, gpus, cpus)
    if not m.specific and m.has(PICK):
        return "which"
    if ctx.topic == "build" and not m.specific:
        if m.has(WISH):
            return "wish"
        if m.has(WHY + "|" + RATE + r"|total|how much|قديش|المجموع"):
            return "about_build"
    return _plan_parts(ctx, m)


def _refines_build(m: Message) -> bool:
    """Is this message a change to the PC we are talking about (and not a question about one part)?"""
    if m.has(PRICE + "|" + LIST) and not m.has(r"what about|how about|شو عن"):
        return bool(m.money) and not m.categories and not m.models
    parts = [c for c in m.parts if c in PART_SLUGS]
    brands = find_build_brands(m.text)
    if m.owned or [x for x in m.models if x.kind != "chipset"]:
        return True
    if [c for c in m.parts if c in ACCESSORY_SLUGS] and not parts:
        return m.has(ADD) and not m.money
    if parts:
        return any(brands) and m.has(SWAP) and set(parts) <= {"gpu", "cpu"}
    return bool(m.money or m.use_case or m.resolution or any(brands) or m.has(CHEAPER + "|" + BETTER))


def _plan_build(ctx: Context, m: Message, gpus: list[Model], cpus: list[Model]) -> str:
    fresh = m.wants_pc and bool(m.money and m.use_case)
    if fresh or ctx.topic not in ("build", "ask"):
        ctx.__init__(topic="ask", last_total=None)
    cpu_brand, gpu_brand = find_build_brands(m.text)
    if m.money:
        ctx.budget = m.money.high or m.money.low
    elif m.has(CHEAPER) and ctx.topic == "build" and ctx.budget:
        ctx.budget, ctx.change = _round5(min(ctx.budget, ctx.last_total or ctx.budget) * 0.85), "cheaper"
    elif m.has(BETTER) and ctx.topic == "build" and ctx.budget and not (m.models or cpu_brand or gpu_brand):
        ctx.budget, ctx.change = _round5(ctx.budget * 1.25), "better"
    ctx.use_case = m.use_case or ctx.use_case
    ctx.resolution = m.resolution or ctx.resolution
    have = set(m.owned_models)
    wanted_gpu, wanted_cpu = [x for x in gpus if x not in have], [x for x in cpus if x not in have]
    if wanted_gpu:
        ctx.gpu_model, ctx.gpu_brand = wanted_gpu[0], None
    elif gpu_brand:
        ctx.gpu_brand, ctx.gpu_model = gpu_brand, None
    if wanted_cpu:
        ctx.cpu_model, ctx.cpu_brand = wanted_cpu[0], None
    elif cpu_brand:
        ctx.cpu_brand, ctx.cpu_model = cpu_brand, None
    extras = m.extras or [c for c in m.parts if c in ACCESSORY_SLUGS]
    ctx.extras = [c for c in dict.fromkeys(ctx.extras + extras) if c not in m.owned]
    ctx.owned = list(dict.fromkeys(ctx.owned + [c for c in m.owned if c in PART_SLUGS]))
    if ctx.budget is None and not ctx.gpu_model:
        ctx.topic = "ask"
        return "ask"
    ctx.topic = "build"
    return "build"


def _plan_parts(ctx: Context, m: Message) -> str:
    categories = m.parts or list(dict.fromkeys({"chipset": "motherboard"}.get(x.kind, x.kind) for x in m.models if x not in m.owned_models))
    mode = "cheapest" if m.has(CHEAPEST) else ("best" if m.has(BEST) else "")
    if categories:
        filters = {c: find_filters(m.text, c) for c in categories}
        pairs = [x for x in m.models if x.kind not in categories and x.kind != "chipset"]
        if not (m.money or m.models or mode or any(filters.values())) and ctx.topic == "parts" and ctx.categories == categories:
            pass  # "which keyboard do you recommend?" about the same list
        elif pairs:
            mode = "fit"
        same = ctx.topic == "parts" and ctx.categories == categories and m.has(CHEAPER + r"|\bother\b|another|غير")
        ctx.money = m.money or (ctx.money if same else Money())
        ctx.categories, ctx.filters, ctx.mode, ctx.models = categories, filters, mode, m.models
        ctx.use_case = m.use_case if ctx.topic != "build" else ctx.use_case
        ctx.topic = "parts"
        return "parts"
    if ctx.topic == "parts" and ctx.categories:
        extra = {c: find_filters(m.text, c) for c in ctx.categories}
        if m.money or m.use_case or m.resolution or mode or any(extra.values()) or m.has(CHEAPER + "|" + BETTER):
            for c in ctx.categories:
                ctx.filters[c] = {**ctx.filters.get(c, {}), **extra[c]}
            ctx.money, ctx.use_case = m.money or ctx.money, m.use_case or ctx.use_case
            if mode or m.has(BETTER):
                ctx.mode = mode or "best"
            if ctx.models and (mode or m.has(CHEAPER + "|" + BETTER) or m.money):
                ctx.models = []
            return "parts"
    return "other"


def _round5(value: float) -> float:
    return float(round(value / 5) * 5)


def find_comparison(m: Message) -> tuple[str, str] | None:
    for a, b, en, ar in COMPARISONS:
        left, right = re.search(a, m.text), re.search(b, m.text)
        if left and right and left.span() != right.span() and m.has(COMPARE):
            return en, ar
    return None


def find_term(m: Message) -> tuple[str, str] | None:
    return next(((en, ar) for pattern, en, ar in GLOSSARY if re.search(pattern, m.text)), None)


# --------------------------------------------------------------------------- step 3: the answers
class Assistant:
    def __init__(self, db: Session, ctx: Context, m: Message):
        self.db, self.ctx, self.m, self.ar = db, ctx, m, m.arabic
        self.state = ToolState()

    def say(self, en: str, ar: str) -> str:
        return ar if self.ar else en

    def money(self, value: float | None) -> str:
        if value is None:
            return "-"
        text = f"{value:,.2f}".rstrip("0").rstrip(".")
        return f"{text} دينار" if self.ar else f"{text} JOD"

    def name(self, category: str, plural: bool = False) -> str:
        if self.ar:
            return AR_CATEGORY[category][1 if plural else 0]
        text = {"ram": "RAM kits", "storage": "drives", "cooler": "coolers"}.get(category) if plural else None
        text = text or CATEGORIES[category]["name" if plural else "singular"]
        return " ".join(w if w[:2].isupper() else w.lower() for w in text.split())

    # ------------------------------------------------------------ small talk and fixed texts
    def answer_greeting(self) -> str:
        return self.say(
            "Hi! I can plan a PC for your budget, find the cheapest price for a part or accessory, and compare models. "
            "To start a build, tell me your budget in JOD and what you'll use the PC for.",
            "أهلاً! أستطيع اقتراح تجميعة حسب ميزانيتك، وإيجاد أرخص سعر لأي قطعة أو ملحق، ومقارنة الموديلات. "
            "للبدء اكتب ميزانيتك بالدينار واستخدامك للجهاز.")

    def answer_thanks(self) -> str:
        return self.say("You're welcome! If you want to change anything or look at another part, just ask.",
                        "على الرحب والسعة! إذا أردت تعديل أي شيء أو البحث عن قطعة أخرى فقط اسأل.")

    def answer_bye(self) -> str:
        return self.say("Bye! Tip: add parts to your wishlist and you'll get an alert when the price drops.",
                        "مع السلامة! نصيحة: أضف القطع إلى قائمة الأمنيات ليصلك تنبيه عند نزول السعر.")

    def answer_help(self) -> str:
        return self.say(
            "I'm this site's shopping assistant. You can ask me for:\n"
            "- A complete PC: \"gaming PC for 900 JOD, I already have a case\"\n"
            "- A part or accessory: \"best graphics card under 500\", \"wireless mouse under 30\"\n"
            "- A comparison: \"RTX 5060 or RTX 5060 Ti?\"\n"
            "- Compatibility: \"does a Ryzen 5 7600 work with a B650 board?\"\n"
            "- An explanation: \"what is a PSU?\"\n"
            "I use the latest prices from iGeek, CompuJordan and Oriental Store.",
            "أنا مساعد التسوق في هذا الموقع. يمكنك أن تسألني عن:\n"
            "- تجميعة كاملة: \"بدي جهاز ألعاب بـ900 دينار وعندي كيس\"\n"
            "- قطعة أو ملحق: \"أفضل كرت شاشة تحت 500\"، \"ماوس لاسلكي تحت 30\"\n"
            "- مقارنة: \"RTX 5060 أو RTX 5060 Ti؟\"\n"
            "- التوافق: \"هل Ryzen 5 7600 يركب على B650؟\"\n"
            "- شرح: \"شو يعني باور؟\"\n"
            "أستخدم آخر الأسعار من iGeek وCompuJordan وOriental Store.")

    def answer_other(self) -> str:
        if found := self.search_by_name():
            return found
        if self.ctx.topic == "build" and self.m.words <= 6:
            return self.say("I'm not sure what to change. You can give me a new budget, say \"cheaper\" or \"better\", pick a brand "
                            "(\"use an AMD card\"), or tell me which parts you already have.",
                            "لم أفهم ما الذي تريد تغييره. يمكنك كتابة ميزانية جديدة، أو \"أرخص\" أو \"أقوى\"، أو اختيار ماركة، أو ذكر القطع الموجودة عندك.")
        return self.say("I can only help with PC parts, accessories and builds, and I didn't find any of those in your message. "
                        "Try something like:\n- Gaming PC for 900 JOD\n- Best monitor under 150\n- RTX 5060 or RTX 5060 Ti?",
                        "أستطيع المساعدة فقط في قطع الكمبيوتر والملحقات والتجميعات، ولم أجد شيئاً منها في رسالتك. جرّب مثلاً:\n"
                        "- جهاز ألعاب بـ900 دينار\n- أفضل شاشة تحت 150\n- RTX 5060 أو RTX 5060 Ti؟")

    def answer_ask(self) -> str:
        ctx = self.ctx
        if ctx.use_case:
            label = AR_FOR_USE[ctx.use_case] if self.ar else USE_LABEL[ctx.use_case]
            return self.say(f"Sure, a PC for {label}. What's your budget in JOD? If you already have some parts, mention them too.",
                            f"تمام، جهاز {label}. كم ميزانيتك بالدينار؟ وإذا عندك قطع جاهزة اذكرها.")
        return self.say("Sure! What's your budget in JOD, and what will you mainly use the PC for "
                        "(gaming, streaming, video editing / 3D, study / office, AI / workstation)?",
                        "تمام! كم ميزانيتك بالدينار، وما الاستخدام الأساسي للجهاز (ألعاب، بث، مونتاج، دراسة/مكتب، ذكاء اصطناعي)؟")

    def answer_ack(self) -> str:
        if self.ctx.topic == "build":
            return self.say("Great. Open the build in the PC Builder to save or change it, or tell me what to adjust: the budget, a brand, "
                            "or parts you already have.",
                            "ممتاز. افتح التجميعة في صفحة التجميع لحفظها أو تعديلها، أو اكتب ما تريد تغييره: الميزانية أو الماركة أو القطع الموجودة عندك.")
        return self.say("OK. What should I look for next? A part, an accessory or a complete PC?", "تمام. عن ماذا أبحث لك الآن؟ قطعة، ملحق، أو جهاز كامل؟")

    def answer_not_sold(self) -> str:
        found = re.search(NOT_SOLD, self.m.text)
        word = next(g for g in found.groups() if g)
        return self.say(f"I don't have store prices for that ({word}). This site compares desktop PC parts, monitors, mice, keyboards and headsets. "
                        "Other users may be selling one in the [marketplace](/marketplace).",
                        f"لا تتوفر لدي أسعار متاجر لـ({word}). الموقع يقارن قطع الكمبيوتر المكتبي والشاشات والماوسات والكيبوردات والسماعات. "
                        "قد تجده معروضاً من مستخدمين آخرين في [السوق](/marketplace).")

    def answer_which(self) -> str:
        return self.say("Which ones do you mean? Write both models, for example \"RTX 5060 or RTX 5060 Ti?\".",
                        "أي موديلات تقصد؟ اكتب الاسمين، مثلاً \"RTX 5060 أو RTX 5060 Ti؟\".")

    def answer_ask_upgrade(self) -> str:
        return self.say("Tell me your current processor and graphics card, and how much you want to spend. For example: "
                        "\"I have a GTX 1650 and want to upgrade for 400 JOD\".",
                        "اكتب لي المعالج وكرت الشاشة الحاليين والمبلغ الذي تريد دفعه. مثلاً: \"عندي GTX 1650 وبدي أرقّي بـ400 دينار\".")

    def answer_glossary(self) -> str:
        return self.say(*find_term(self.m))

    def answer_concept(self) -> str:
        return self.say(*find_comparison(self.m))

    def answer_faq(self) -> str:
        return next(self.say(en, ar) for pattern, en, ar in FAQ if self.m.has(pattern))

    def answer_wish(self) -> str:
        return self.say("I pick parts by performance, price and compatibility, so I can't plan a whole build around looks, size or noise. "
                        "Open the build in the PC Builder and swap the case or cooler for one you like; it checks that everything still fits.",
                        "أختار القطع حسب الأداء والسعر والتوافق، ولا أستطيع بناء تجميعة كاملة حسب الشكل أو الحجم أو الصوت. "
                        "افتح التجميعة في صفحة التجميع وبدّل الكيس أو المبرد بما يعجبك، والصفحة تتأكد من التوافق.")

    def answer_stores(self) -> str:
        stores = self.db.scalars(select(Store).order_by(Store.id)).all()
        names = "\n".join(f"- {s.name} ({s.base_url.split('//')[-1].strip('/')})" for s in stores)
        return self.say(f"I compare prices from these stores in Jordan:\n{names}\nYou buy from the store itself; this site links you to the product page.",
                        f"أقارن الأسعار من هذه المتاجر في الأردن:\n{names}\nالشراء يتم من المتجر نفسه، والموقع يوصلك إلى صفحة المنتج.")

    def answer_alerts(self) -> str:
        return self.say("Open the product, press \"Track price\" and enter the price you'd like to pay. "
                        "You'll get a notification on the site, and an e-mail if e-mails are turned on, as soon as a store reaches it. "
                        "You need to be logged in; everything you track is in your [wishlist](/wishlist).",
                        "افتح صفحة المنتج واضغط \"Track price\" واكتب السعر الذي يناسبك. سيصلك إشعار على الموقع، وبريد إلكتروني إذا كان مفعلاً، "
                        "عندما يصل أحد المتاجر إلى هذا السعر. يجب تسجيل الدخول، وكل ما تتابعه موجود في [قائمة الأمنيات](/wishlist).")

    # ------------------------------------------------------------ about the products we just listed
    def shown(self) -> list[Product]:
        rows = {p.id: p for p in self.db.scalars(select(Product).where(Product.id.in_(self.ctx.shown)).options(selectinload(Product.best_store)))}
        return [rows[i] for i in self.ctx.shown if i in rows]

    def answer_pick(self) -> str:
        items = [p for p in self.shown() if p.in_stock and p.best_price]
        if not items:
            return self.answer_which()
        strong = [p for p in items if self.metric(p) >= max(map(self.metric, items)) * 0.6]
        if items[0].category in ("mouse", "keyboard", "headset", "case"):  # ranked by price, so "per JOD" says nothing
            choice = max(strong, key=lambda p: (min(p.offer_count, 2), self.metric(p)))
            why = self.say("it's sold by more than one store, so it's a common model with easy warranty" if choice.offer_count > 1
                           else "it's the best equipped one of the list for the money", "وهو الأفضل من القائمة مقابل السعر")
        else:
            choice = max(strong, key=lambda p: self.metric(p) / float(p.best_price))
            why = self.say("it gives you the most for the money in that list", "وهو يعطيك أكثر قيمة مقابل السعر في القائمة")
        top = max(items, key=self.metric)
        lines = [self.say(f"I'd take this one, because {why}:", f"أنصحك بهذا، {why}:"), self.line(choice)]
        if top is not choice and top.category in ("gpu", "cpu"):
            lines += [self.say("If speed matters more than price:", "وإذا كانت السرعة أهم من السعر:"), self.line(top)]
        return "\n".join(lines)

    def answer_rate_shown(self) -> str:
        first = next(iter(self.shown()), None)
        name = str((first.specs or {}).get("chip") or (first.specs or {}).get("model") or "") if first else ""
        x = next((Model(kind, k) for kind, table in (("gpu", GPUS), ("cpu", CPUS)) for k in table if Model(kind, k).label == name), None)
        if x is None:
            return self.answer_other()
        self.ctx.models = [x]
        return self.answer_rate().split("\n")[0]

    # ------------------------------------------------------------ marketplace and shops
    def answer_sell(self) -> str:
        return self.say("You can list it for free: [create a listing](/marketplace/new), add photos, the condition and your price. "
                        "If you have several things to sell, [open your own shop](/shops/new) and they'll all be on one page.",
                        "يمكنك عرضها مجاناً: [أضف إعلاناً](/marketplace/new) مع الصور والحالة والسعر. "
                        "وإذا عندك عدة قطع، [افتح متجرك الخاص](/shops/new) لتظهر كلها في صفحة واحدة.")

    def answer_open_shop(self) -> str:
        return self.say("Go to [open a shop](/shops/new) (you need to be logged in), give it a name, a description, your city and a logo. "
                        "Everything you list after that is linked to the shop, and anyone can see all your items on its page.",
                        "ادخل إلى [فتح متجر](/shops/new) بعد تسجيل الدخول، واكتب الاسم والوصف والمدينة وأضف شعاراً. "
                        "كل ما تعرضه بعدها يرتبط بالمتجر، ويستطيع أي شخص رؤية كل قطعك في صفحته.")

    def answer_shops(self) -> str:
        shops = tool_list_shops(self.db, self.state, {})["shops"]
        if not shops:
            return self.say("No one has opened a shop yet. You can [open the first one](/shops/new).",
                            "لا يوجد متاجر بعد. يمكنك [فتح أول متجر](/shops/new).")
        lines = [f"- [{s['name']}]({s['link']}) · {s['city'] + ' · ' if s['city'] else ''}"
                 + self.say(f"{s['items_for_sale']} item{'' if s['items_for_sale'] == 1 else 's'}", f"{s['items_for_sale']} قطعة") for s in shops]
        return self.say("These users have a shop here:\n", "هذه متاجر المستخدمين في الموقع:\n") + "\n".join(lines)

    def answer_used(self) -> str:
        category = next(iter(self.m.categories), None) or next((x.kind for x in self.m.models if x.kind in CATEGORIES), None)
        query = self.m.models[0].key if self.m.models else None
        args = {"category": category, "query": query, "max_price": self.m.money.high}
        rows = tool_search_marketplace(self.db, self.state, args)["listings"]
        rows = [r for r in rows if r["condition"] != "new"]
        if not rows:
            what = self.m.models[0].label if self.m.models else (self.name(category, True) if category else self.say("items", "القطع"))
            return self.say(f"No one is selling used {what} like that right now. New listings appear in the [marketplace](/marketplace), "
                            "or I can look for the cheapest new one.",
                            f"لا يوجد حالياً عرض مستعمل ({what}) بهذه المواصفات. الإعلانات الجديدة تظهر في [السوق](/marketplace)، "
                            "أو أبحث لك عن أرخص قطعة جديدة.")
        lines = [f"- [{r['title']}]({r['link']}) · {self.money(r['price_jod'])}{' · ' + r['city'] if r['city'] else ''}" for r in rows[:6]]
        return self.say("Used items from other users right now:\n", "قطع مستعملة معروضة من المستخدمين حالياً:\n") + "\n".join(lines) + \
            self.say("\nTest the item before you pay.", "\nجرّب القطعة قبل الدفع.")

    # ------------------------------------------------------------ finding products
    def load(self, category: str, in_stock: bool = True) -> list[Product]:
        stmt = select(Product).where(Product.category == category, Product.offer_count > 0, Product.best_price.is_not(None))
        if in_stock:
            stmt = stmt.where(Product.in_stock.is_(True))
        return list(self.db.scalars(stmt.options(selectinload(Product.best_store)).order_by(Product.best_price, Product.id)))

    def matches(self, p: Product, key: str, value) -> bool:
        s = p.specs or {}
        if key == "brand":
            return (p.brand or "").lower() == str(value).lower()
        if key == "size_in":
            return s.get(key) is not None and abs(float(s[key]) - value) <= 0.6
        if key.endswith("_min"):
            spec = {"refresh_min": "refresh_hz", "capacity_min": "capacity_gb", "vram_min": "vram_gb", "wattage_min": "wattage"}[key]
            return (s.get(spec) or 0) >= value * 0.93
        if key == "storage_type" and value == "SSD":
            return s.get(key) not in (None, "HDD")
        if key == "cpu_brand":
            return (p.brand or "").lower() == value
        if key == "ultrawide":
            return s.get("resolution") in ("3440x1440", "2560x1080", "5120x1440")
        if key == "model":
            return any(str(s.get("chip") or s.get("model") or s.get("chipset") or "").lower() == x.label.lower() for x in value)
        if isinstance(value, bool):
            return bool(s.get(key)) is value
        return str(value).lower() in str(s.get(key) or "").lower()

    def metric(self, p: Product) -> float:
        """Rough quality score, only used to rank products of the same category."""
        s, price = p.specs or {}, float(p.best_price)
        match p.category:
            case "gpu":
                return s.get("score") or 0
            case "cpu":
                heavy = self.ctx.use_case in ("creator", "workstation", "streaming")
                return (s.get("multi_score") if heavy else s.get("gaming_score")) or 0
            case "monitor":
                size = float(s.get("size_in") or 24)
                hz = min(s.get("refresh_hz") or 60, 280)
                points = RES_POINTS.get(s.get("resolution"), 5) + {"OLED": 30, "IPS": 6}.get(s.get("panel"), 0) + min(size, 34) * 0.4
                return points + hz * (0.06 if self.ctx.use_case in ("creator", "office", "workstation") else 0.14)
            case "ram":
                return min(s.get("capacity_gb") or 0, 64) + min(s.get("speed_mhz") or 0, 6400) / 400 + (6 if (s.get("modules") or 1) >= 2 else 0)
            case "storage":
                fast = {"NVMe SSD": 30, "SATA SSD": 12, "SSD": 12}.get(s.get("storage_type"), 0)
                return fast + (s.get("pcie_gen") or 0) * 4 + min(s.get("capacity_gb") or 0, 2000) / 50
            case "psu":
                known = 10 if p.brand in REPUTABLE_PSU_BRANDS else 0
                return known + EFFICIENCY_RANK.get(s.get("efficiency"), 0.5) * 4 + min(s.get("wattage") or 0, 1000) / 60
            case "motherboard":
                return {"X": 4, "Z": 4, "B": 3}.get((s.get("chipset") or "")[:1], 1) + (1 if s.get("wifi") else 0) + price / 400
            case "cooler":
                return (s.get("tdp_rating_w") or 0) / 40 + (s.get("radiator_mm") or 0) / 60 + price / 60
        # Mice, keyboards, headsets, cases: no benchmark exists. Price is a fair hint of quality,
        # and being sold by several stores is a hint that it is a popular model.
        return price * (1 + 0.12 * min(p.offer_count - 1, 2)) * (1.1 if s.get("connection") == "Wireless" else 1)

    def distinct(self, items: list[Product], limit: int) -> list[Product]:
        """One card per graphics chip / one box per processor, otherwise five RTX 5090s fill the list."""
        seen, out = Counter(), []
        for p in items:
            key = (p.specs or {}).get("chip") or (p.specs or {}).get("model") or p.id
            if seen[key]:
                continue
            seen[key] += 1
            out.append(p)
        return out[:limit]

    def select(self, category: str, limit: int) -> tuple[str, list[Product], list[str]]:
        """-> (how the list was made, products, wishes we had to drop because nothing matches)"""
        ctx, money = self.ctx, self.ctx.money
        filters = dict(ctx.filters.get(category, {}))
        own = [x for x in ctx.models if {"chipset": "motherboard"}.get(x.kind, x.kind) == category]
        if own:
            filters["model"] = own
        if ctx.mode == "fit":
            filters |= self.fit_filters(category, [x for x in ctx.models if x not in own])
        if ctx.use_case == "gaming" and category in ("mouse", "keyboard", "headset"):
            filters.setdefault("gaming", True)
        if ctx.use_case in ("gaming", "streaming") and category == "monitor":
            filters.setdefault("refresh_min", 120)
        pool = self.load(category)
        low = money.low if not money.approx else None
        high = money.high * 1.15 if money.approx and money.high else money.high
        if money.approx and money.high:
            low = money.high * 0.6
        priced = [p for p in pool if (low is None or p.best_price >= low) and (high is None or p.best_price <= high)]
        extra = [f for f in ("score_min", "score_max", "gaming_min") if f in filters]
        special = {f: filters.pop(f) for f in extra}
        if special:
            def balanced(p: Product) -> bool:
                s = p.specs or {}
                return (special.get("score_min", 0) <= (s.get("score") or 0) <= special.get("score_max", 999)
                        and (s.get("gaming_score") or 0) >= special.get("gaming_min", 0))
            priced = [p for p in priced if balanced(p)] or priced

        dropped: list[str] = []
        found = [p for p in priced if all(self.matches(p, k, v) for k, v in filters.items())]
        for key in ("gaming", "color", "panel", "layout", "shape", "curved", "efficiency", "wifi", "radiator_mm", "brand", "refresh_min",
                    "noise_cancelling", "switch_type", "cooler_type", "connection", "size_in", "resolution", "storage_type", "capacity_gb", "capacity_min"):
            if found:
                break
            if key in filters and category_keeps(category, key):
                dropped.append(key)
                del filters[key]
                found = [p for p in priced if all(self.matches(p, k, v) for k, v in filters.items())]
        dropped = [d for d in dropped if d != "gaming"]
        if not found:
            return "none", [], []
        if "capacity_min" in filters:  # "2tb ssd" means 2 TB, not 4 TB
            exact = [p for p in found if (p.specs.get("capacity_gb") or 0) <= filters["capacity_min"] * 1.1]
            found = exact or found
        if "wattage_min" in filters:
            exact = [p for p in found if (p.specs.get("wattage") or 0) <= filters["wattage_min"] + 100]
            found = exact or found

        if ctx.mode == "cheapest" or own:
            unique = category in ("gpu", "cpu") and not own
            return "cheapest", self.distinct(found, limit) if unique else found[:limit], dropped
        if ctx.mode == "best" or money:
            sensible = found
            if category in ("gpu", "cpu"):  # a GT 710 is not one of the best cards, even if only five fit the budget
                top = max(map(self.metric, found))
                sensible = [p for p in found if self.metric(p) >= top * 0.3]
            if ctx.mode == "best" and not money and category not in ("gpu", "cpu"):
                sensible = found[: max(1, math.ceil(len(found) * 0.92))]  # not the 900 JOD collector's keyboard
            ranked = sorted(sensible, key=lambda p: (-self.metric(p), p.best_price))
            return "best", self.distinct(ranked, limit), dropped
        exact_parts = {"capacity_gb", "capacity_min", "wattage_min", "socket", "memory_type", "vram_min", "storage_type"} & set(filters)
        if ctx.mode == "fit" and category == "gpu":
            ranked = sorted(found, key=lambda p: (-self.metric(p), p.best_price))
            return "fit", self.distinct(ranked, limit), dropped
        if exact_parts:
            if category == "psu":
                found = [p for p in found if p.brand in REPUTABLE_PSU_BRANDS] or found
            return "cheapest", self.distinct(found, limit) if category == "cpu" else found[:limit], dropped
        return "levels", self.levels(category, found), dropped

    def fit_filters(self, category: str, models: list[Model]) -> dict:
        f: dict = {}
        for x in models:
            if category == "motherboard" and x.kind == "cpu" and x.socket:
                f["socket"] = x.socket
            if category == "cpu" and x.kind == "chipset":
                f["socket"] = x.socket
            if category == "ram" and x.socket:
                memory = memory_of(x.socket)
                if len(memory) == 1:
                    f["memory_type"] = memory[0]
            if category == "psu" and x.watts:
                f["wattage_min"] = psu_for(x)
            if category == "gpu" and x.kind == "cpu" and x.score:
                f["score_max"], f["score_min"] = x.score * 0.8, x.score * 0.2
            if category == "cpu" and x.kind == "gpu" and x.score:
                f["gaming_min"] = min(x.score / 0.8, 85)
        return f

    def levels(self, category: str, items: list[Product]) -> list[Product]:
        """Three price levels: a good cheap one, a good middle one and a strong one."""
        cuts: list[list[Product]]
        if category == "gpu":
            cuts = [[p for p in items if low <= self.metric(p) < high] for low, high in ((20, 33), (33, 55), (55, 90))]
            return [c[0] for c in cuts if c]  # items are sorted by price
        if category == "monitor" and any((p.specs or {}).get("resolution") == "QHD" for p in items):
            cuts = [[p for p in items if p.specs.get("resolution") == r and 23 <= float(p.specs.get("size_in") or 0) <= 32
                     and (r != "Full HD" or (p.specs.get("refresh_hz") or 0) >= 100)] for r in ("Full HD", "QHD", "4K")]
            return [c[0] for c in cuts if c] or items[:3]
        if category == "psu":
            items = [p for p in items if p.brand in REPUTABLE_PSU_BRANDS and EFFICIENCY_RANK.get(p.specs.get("efficiency"), 0) >= 1.5] or items
            cuts = [[p for p in items if low <= (p.specs.get("wattage") or 0) < high] for low, high in ((550, 700), (700, 850), (850, 1100))]
            return [c[0] for c in cuts if c] or items[:3]
        if category in ("ram", "storage"):
            sizes = (16, 32, 64) if category == "ram" else (1000, 2000, 4000)
            fast = [p for p in items if p.specs.get("storage_type") == "NVMe SSD" or p.specs.get("memory_type") == "DDR5"] or items
            cuts = [[p for p in fast if size * 0.93 <= (p.specs.get("capacity_gb") or 0) <= size * 1.1] for size in sizes]
            return [c[0] for c in cuts if c] or items[:3]
        n = len(items)
        if n <= 3:
            return items
        cuts = [items[int(n * a): max(int(n * b), int(n * a) + 1)] for a, b in ((.15, .4), (.45, .7), (.75, .92))]
        popular = [max(c, key=lambda p: (min(p.offer_count, 2) if category in ACCESSORY_SLUGS else 0, self.metric(p) / float(p.best_price))) for c in cuts]
        return list(dict.fromkeys(popular))

    def line(self, p: Product, prefix: str = "") -> str:
        self.state.remember([p])
        store = p.best_store.name if p.best_store else ""
        return f"- {prefix}{p.name} [[product:{p.id}]]{' · ' + store if store else ''}"

    # ------------------------------------------------------------ "show me parts"
    def answer_parts(self) -> str:
        ctx = self.ctx
        if not ctx.models and (named := self.search_by_name(ctx.categories)):
            return named
        if len(ctx.models) == 1 and ctx.mode != "fit":
            return self.one_model(ctx.models[0])
        blocks = []
        for category in ctx.categories[:3]:
            blocks.append(self.part_list(category, 5 if len(ctx.categories) == 1 else 3))
        return "\n".join(blocks)

    def part_list(self, category: str, limit: int) -> str:
        ctx, plural = self.ctx, self.name(category, True)
        how, items, dropped = self.select(category, limit)
        limit_text = self.limit_text()
        if not items:
            cheapest = self.select_cheapest_ignoring_money(category)
            hint = ""
            if cheapest:
                hint = self.say(f" The cheapest one that fits is:\n{self.line(cheapest)}", f" أرخص خيار مناسب هو:\n{self.line(cheapest)}")
            return self.say(f"I found no {plural} in stock{limit_text} right now.{hint}", f"لا يوجد في فئة {plural} قطع متوفرة{limit_text} حالياً.{hint}")
        kept = [self.wish_label(k, v) for k, v in ctx.filters.get(category, {}).items() if k not in dropped]
        asked = f" ({self.say(', ', '، ').join(kept)})" if kept else ""
        fits = ""
        if ctx.mode == "fit":
            names = self.say(" and ", " و").join(x.label for x in ctx.models)
            fits = self.say(f" for the {names}", f" مناسبة لـ {names}")
        if how == "cheapest":
            head = self.say(f"The cheapest {plural} in stock{limit_text}{fits}{asked}:", f"أرخص {plural} المتوفرة{limit_text}{fits}{asked}:")
        elif how == "levels":
            head = self.say(f"Good {plural} at different prices{fits}{asked}:", f"خيارات جيدة من {plural} بأسعار مختلفة{fits}{asked}:")
        elif how == "fit":
            head = self.say(f"Graphics cards that are well balanced{fits}, fastest first:", f"كروت شاشة متوازنة{fits}، الأسرع أولاً:")
        else:
            order = self.say(", fastest first", "، الأسرع أولاً") if category in ("gpu", "cpu") else ""
            head = self.say(f"The best {plural} in stock{limit_text}{fits}{asked}{order}:", f"أفضل {plural} المتوفرة{limit_text}{fits}{asked}{order}:")
        lines = [head] + [self.line(p, self.level_label(p, how)) for p in items]
        if dropped:
            wishes = self.say(", ", "، ").join(self.wish_label(d, ctx.filters[category].get(d)) for d in dropped)
            lines.insert(0, self.say(f"Nothing in stock matches everything you asked for, so I left out: {wishes}.",
                                     f"لا يوجد خيار متوفر يطابق كل الشروط، فتجاوزت: {wishes}."))
        if category == "gpu" and how == "cheapest" and items[0].specs.get("score", 99) < 9:
            gaming = next((p for p in self.load("gpu") if (p.specs.get("score") or 0) >= 20), None)
            if gaming:
                lines.append(self.say("Cards like the GT 610 or GT 710 only give you a picture on the screen. The cheapest one that's good for games:",
                                      "كروت مثل GT 610 وGT 710 لعرض الصورة فقط. أرخص كرت مناسب للألعاب:"))
                lines.append(self.line(gaming))
        if category == "ram" and ctx.mode == "fit" and any(x.socket and len(memory_of(x.socket)) > 1 for x in ctx.models):
            lines.append(self.say("This platform takes DDR4 or DDR5 depending on the motherboard, so check the board before you buy.",
                                  "هذه المنصة تدعم DDR4 أو DDR5 حسب اللوحة الأم، فتأكد من لوحتك قبل الشراء."))
        if how == "best" and category in ("mouse", "keyboard", "headset", "case") and not ctx.money:
            lines.append(self.say("Tell me your budget and I'll narrow it down.", "اكتب ميزانيتك لأختار لك الأنسب."))
        return "\n".join(lines)

    def select_cheapest_ignoring_money(self, category: str) -> Product | None:
        money, mode = self.ctx.money, self.ctx.mode
        self.ctx.money, self.ctx.mode = Money(low=money.low if not money.high else None), mode if mode == "fit" else "cheapest"
        items = self.select(category, 1)[1]
        self.ctx.money, self.ctx.mode = money, mode
        return min(items, key=lambda p: p.best_price) if items else None

    def limit_text(self) -> str:
        money = self.ctx.money
        if not money:
            return ""
        if money.approx:
            return self.say(f" around {self.money(money.high)}", f" بحدود {self.money(money.high)}")
        if money.low and money.high:
            return self.say(f" between {money.low:g} and {self.money(money.high)}", f" بين {money.low:g} و{self.money(money.high)}")
        if money.high:
            return self.say(f" under {self.money(money.high)}", f" تحت {self.money(money.high)}")
        return self.say(f" over {self.money(money.low)}", f" فوق {self.money(money.low)}")

    def level_label(self, p: Product, how: str) -> str:
        if how == "levels" and p.category == "gpu":
            score = self.metric(p)
            level = "4K" if score >= 55 else ("1440p" if score >= 33 else "1080p")
            return self.say(f"**{level}:** ", f"**{level}:** ")
        if how == "levels" and p.category == "monitor" and p.specs.get("resolution"):
            return f"**{p.specs['resolution']}:** "
        return ""

    def wish_label(self, key: str, value) -> str:
        if key == "size_in":
            return self.say(f"{value} inch", f"{value} بوصة")
        if key == "refresh_min":
            return f"{value or 120} Hz"
        if key == "wattage_min":
            return f"{value} W"
        if key == "vram_min":
            return f"{value} GB VRAM"
        if key == "radiator_mm":
            return f"{value} mm"
        if key == "chip_maker":
            return str(value).upper() if value != "intel" else "Intel"
        if key == "cpu_brand":
            return "AMD" if value == "amd" else "Intel"
        if key == "capacity_min":
            return f"{value // 1000} TB" if value >= 1000 else f"{value} GB"
        if key == "capacity_gb":
            return f"{value} GB"
        words = {"Mechanical": "ميكانيكي", "Membrane": "غشائي", "Magnetic (Hall effect)": "مغناطيسي", "Wireless": "لاسلكي", "Wired": "سلكي",
                 "White": "أبيض", "Black": "أسود", "Pink": "وردي", "Red": "أحمر", "Blue": "أزرق", "Liquid": "مائي", "Air": "هوائي",
                 "Full size": "حجم كامل", "Vertical": "عمودي"}
        if self.ar and str(value) in words:
            return words[value]
        flags = {"ultrawide": ("ultrawide", "عريضة"), "curved": ("curved", "منحنية"), "wifi": ("Wi-Fi", "واي فاي"), "noise_cancelling": ("noise cancelling", "عزل الضوضاء")}
        return self.say(*flags[key]) if key in flags else str(value)

    # ------------------------------------------------------------ one model: price, stock, what it's good for
    def one_model(self, x: Model) -> str:
        category = {"chipset": "motherboard"}.get(x.kind, x.kind)
        self.ctx.categories = [category]
        same = [p for p in self.load(category) if self.matches(p, "model", [x])]
        low, high = self.ctx.money.low, self.ctx.money.high
        fits = [p for p in same if (low is None or p.best_price >= low) and (high is None or p.best_price <= high)]
        wishes = {k: v for k, v in self.ctx.filters.get(category, {}).items() if k in ("wifi", "brand", "form_factor", "vram_min")}
        fits = [p for p in fits if all(self.matches(p, k, v) for k, v in wishes.items())] or fits
        what = self.say(f"{x.label} boards", f"لوحات {x.label}") if x.kind == "chipset" else x.label
        if fits:
            best = fits[0]
            store = best.best_store.name if best.best_store else ""
            head = self.say(f"The cheapest {what if x.kind != 'chipset' else x.label + ' board'} in stock is {self.money(float(best.best_price))} at {store}.",
                            f"أرخص {what} متوفر حالياً بسعر {self.money(float(best.best_price))} من {store}.")
            lines = [head] + [self.line(p) for p in fits[:5]]
            if x.kind == "gpu" and x.score:
                lines.append(self.verdict(x))
            return "\n".join(lines)
        if same:
            return self.say(f"No {what} in stock{self.limit_text()}. The cheapest is:\n{self.line(same[0])}",
                            f"لا يوجد {what} متوفر{self.limit_text()}. الأرخص هو:\n{self.line(same[0])}")
        lines = [self.say(f"None of the three stores has the {x.label} in stock right now.", f"{x.label} غير متوفر حالياً في المتاجر الثلاثة.")]
        near = self.nearest(x, category)
        if near:
            lines.append(self.say("The closest in performance that you can buy:", "الأقرب في الأداء والمتوفر حالياً:"))
            lines += [self.line(p) for p in near]
        return "\n".join(lines)

    def nearest(self, x: Model, category: str) -> list[Product]:
        if not x.score:
            return []
        key = "score" if x.kind == "gpu" else "gaming_score"
        pool = [p for p in self.load(category) if p.specs.get(key)]
        ranked = sorted(pool, key=lambda p: (abs(p.specs[key] - x.score), p.best_price))
        return self.distinct(ranked, 3)

    def verdict(self, x: Model) -> str:
        vram = self.either(self.sizes(x))
        level = next((r for r in ("4k", "1440p", "1080p") if x.score >= SCORE_FOR[r]), None)
        memory = self.say(f", {vram} GB of memory", f"، وذاكرته {vram}GB") if vram else ""
        if level is None:
            return self.say(f"It's an entry-level card{memory}: fine for older and lighter games at 1080p with low settings.",
                            f"كرت مبتدئ{memory}: مناسب للألعاب القديمة والخفيفة على 1080p بإعدادات منخفضة.")
        text = {"4k": ("It's strong enough for 4K gaming", "قوي بما يكفي للألعاب على 4K"),
                "1440p": ("It's a good match for 1440p gaming; at 4K you'd have to lower the settings", "مناسب للألعاب على 1440p، وعلى 4K ستحتاج لتخفيف الإعدادات"),
                "1080p": ("It's a good match for 1080p gaming; at 1440p you'd have to lower the settings in new games", "مناسب للألعاب على 1080p، وعلى 1440p ستحتاج لتخفيف الإعدادات في الألعاب الجديدة")}[level]
        return self.say(text[0], text[1]) + memory + "."

    def answer_rate(self) -> str:
        x, asked = self.ctx.models[0], self.m.resolution
        lines = []
        if x.kind == "gpu" and x.score:
            if asked:
                good = x.score >= SCORE_FOR[asked]
                close = not good and x.score >= SCORE_FOR[asked] * 0.75
                name = asked.upper() if asked == "4k" else asked
                if good:
                    lines.append(self.say(f"Yes, the {x.label} is strong enough for {name} gaming.", f"نعم، {x.label} قوي بما يكفي للألعاب على {name}."))
                elif close:
                    lines.append(self.say(f"The {x.label} can do {name}, but you'll have to lower the settings in newer games.",
                                          f"{x.label} يعمل على {name} لكن ستحتاج لتخفيف الإعدادات في الألعاب الجديدة."))
                else:
                    lines.append(self.say(f"No, the {x.label} is too weak for new games at {name}.", f"لا، {x.label} ضعيف للألعاب الجديدة على {name}."))
            else:
                lines.append(f"**{x.label}:** {self.verdict(x)}")
            if self.m.use_case in ("creator", "workstation"):
                sizes = self.sizes(x)
                vram, roomy = self.either(sizes), min(sizes) >= 12
                lines.append(self.say(f"For editing, 3D or AI its {vram} GB of memory is {'comfortable' if roomy else 'on the low side'}.",
                                      f"للمونتاج والـ3D والذكاء الاصطناعي ذاكرته {vram}GB {'مريحة' if roomy else 'قليلة نوعاً ما'}."))
        elif x.kind == "cpu" and x.score:
            cores = CPUS[x.key][0]
            level = ("top-tier", "من الفئة العليا") if x.score >= 85 else (("strong", "قوي") if x.score >= 65 else (("decent", "جيد") if x.score >= 45 else ("entry-level", "مبتدئ")))
            lines.append(self.say(f"The {x.label} is a {level[0]} gaming processor with {cores} cores; "
                                  f"it can feed a graphics card up to about the {self.card_for(x.score)} without holding it back much.",
                                  f"{x.label} معالج {level[1]} للألعاب بـ{cores} أنوية، ويناسب كرت شاشة حتى فئة {self.card_for(x.score)} تقريباً."))
        else:
            return self.one_model(x)
        lines.append(self.one_model(x).split("\n" + self.verdict(x))[0] if x.kind == "gpu" else self.one_model(x))
        return "\n".join(lines)

    def card_for(self, cpu_score: float) -> str:
        """The strongest current card that a processor with this gaming score still keeps busy."""
        current = [k for k in ("rtx 5050", "rtx 5060", "rtx 5060 ti", "rtx 5070", "rtx 5070 ti", "rtx 5080", "rtx 5090")
                   if k in GPUS and GPUS[k][2] <= cpu_score * 0.8]
        return Model("gpu", current[-1] if current else "rtx 5050").label

    # ------------------------------------------------------------ comparisons
    def answer_compare(self) -> str:
        models = self.ctx.pair
        kind = models[0].kind
        unknown = [x.label for x in models if x.score is None]
        known = [x for x in models if x.score is not None]
        if len(known) < 2:
            return self.say(f"I don't have performance data for {' and '.join(unknown)}, so I can't compare them fairly.",
                            f"لا تتوفر لدي بيانات أداء لـ {' و'.join(unknown)} فلا أستطيع مقارنتها بشكل عادل.")
        pool, lines, offers = self.load(kind), [], {}
        for x in known:
            offer = next((p for p in pool if self.matches(p, "model", [x])), None)
            offers[x] = offer
            if kind == "gpu":
                memory = self.either(self.sizes(x))
                facts = self.say(f"{memory} GB, about {x.watts} W", f"{memory}GB، حوالي {x.watts} واط")
            else:
                cores, threads = CPUS[x.key][:2]
                facts = self.say(f"{cores} cores / {threads} threads, socket {x.socket}", f"{cores} أنوية / {threads} مسار، سوكيت {x.socket}")
            if offer:
                self.state.remember([offer])
                price = self.say(f"from [[product:{offer.id}]] at {offer.best_store.name}", f"يبدأ من [[product:{offer.id}]] في {offer.best_store.name}")
            else:
                price = self.say("not in stock right now", "غير متوفر حالياً")
            lines.append(f"- **{x.label}**: {facts} · {price}")
        first, second = sorted(known, key=lambda x: -x.score)[:2]
        lead = round((first.score / second.score - 1) * 100)
        if lead < 4:
            text = self.say(f"The {first.label} and the {second.label} are about equally fast in games.",
                            f"{first.label} و{second.label} متقاربان جداً في الألعاب.")
        else:
            text = self.say(f"The {first.label} is roughly {lead}% faster in games than the {second.label}.",
                            f"{first.label} أسرع بحوالي {lead}% في الألعاب من {second.label}.")
        out = [text, *lines]
        if kind == "cpu":
            a, b = CPUS[first.key][7], CPUS[second.key][7]
            if a and b and abs(a / b - 1) >= 0.08:
                multi, other = (first, second) if a > b else (second, first)
                more = round((max(a, b) / min(a, b) - 1) * 100)
                out.append(self.say(f"In editing, 3D and other work that uses all cores, the {multi.label} is about {more}% faster than the {other.label}.",
                                    f"في المونتاج والـ3D والأعمال التي تستخدم كل الأنوية، {multi.label} أسرع بحوالي {more}% من {other.label}."))
        out.append(self.value_verdict(first, second, offers, lead))
        if unknown:
            out.append(self.say(f"I have no performance data for: {', '.join(unknown)}.", f"لا تتوفر لدي بيانات أداء لـ: {', '.join(unknown)}."))
        return "\n".join(line for line in out if line)

    def sizes(self, x: Model) -> list[int]:
        """Memory sizes of a graphics card as sold: in stock first, else any listing, else the reference one."""
        same = [p for p in self.load("gpu", in_stock=False) if self.matches(p, "model", [x])]
        sold = [p for p in same if p.in_stock] or same
        found = sorted({int(p.specs["vram_gb"]) for p in sold if (p.specs or {}).get("vram_gb")})
        return found or ([GPUS[x.key][0]] if x.key in GPUS else [])

    def either(self, sizes: list[int]) -> str:
        return self.say(" or ", " أو ").join(map(str, sizes))

    def answer_pair_price(self) -> str:
        pair = self.ctx.pair
        pool = self.load(pair[0].kind, in_stock=False)  # cheapest first
        lines, stocked, listed = [], {}, {}
        for x in pair:
            same = [p for p in pool if self.matches(p, "model", [x])]
            sold = [p for p in same if p.in_stock]
            if sold:
                stocked[x] = float(sold[0].best_price)
                by_size = {}
                for p in sold:  # an 8 GB and a 16 GB card are not the same purchase
                    by_size.setdefault((p.specs or {}).get("vram_gb") if x.kind == "gpu" else None, p)
                for size, p in by_size.items():
                    label = f"{x.label} {int(size)}GB" if size else x.label
                    store = p.best_store.name if p.best_store else ""
                    self.state.remember([p])
                    lines.append(self.say(f"- **{label}**: from [[product:{p.id}]] at {store}", f"- **{label}**: يبدأ من [[product:{p.id}]] في {store}"))
            elif same:
                listed[x] = float(same[0].best_price)
                self.state.remember([same[0]])
                lines.append(self.say(f"- **{x.label}**: out of stock, last listed at [[product:{same[0].id}]]",
                                      f"- **{x.label}**: غير متوفر، آخر سعر معروض [[product:{same[0].id}]]"))
            else:
                lines.append(self.say(f"- **{x.label}**: none of the three stores lists it", f"- **{x.label}**: غير معروض في المتاجر الثلاثة"))

        if len(stocked) >= 2:
            low, high = sorted(stocked, key=stocked.get)[:2]
            diff = round(stocked[high] - stocked[low], 2)
            head = (self.say(f"The {low.label} is cheaper: {self.money(diff)} less than the {high.label}.",
                             f"{low.label} أرخص بـ{self.money(diff)} من {high.label}.") if diff else
                    self.say(f"The {low.label} and the {high.label} start at the same price.", f"{low.label} و{high.label} بنفس السعر."))
        elif stocked:
            have = next(iter(stocked))
            head = self.say(f"Only the {have.label} can be bought right now, from {self.money(stocked[have])}.",
                            f"المتوفر حالياً هو {have.label} فقط، ويبدأ من {self.money(stocked[have])}.")
            for x, price in listed.items():
                diff = round(abs(stocked[have] - price), 2)
                word = self.say("less" if price < stocked[have] else "more", "أقل" if price < stocked[have] else "أعلى")
                head += " " + self.say(f"The {x.label} is out of stock; its last listed price was {self.money(diff)} {word}.",
                                       f"{x.label} غير متوفر، وآخر سعر معروض له {word} بـ{self.money(diff)}.")
        else:
            names = self.say(" or ", " أو ").join(x.label for x in pair)
            head = self.say(f"Neither {names} is in stock right now.", f"لا يتوفر حالياً {names}.")
        return "\n".join([head] + lines)

    def value_verdict(self, fast: Model, slow: Model, offers: dict, lead: int) -> str:
        a, b = offers[fast], offers[slow]
        if not a or not b:
            if one := (a or b):
                label = fast.label if a else slow.label
                return self.say(f"Only the {label} can be bought in Jordan's three stores today.", f"فقط {label} متوفر اليوم في المتاجر الثلاثة.") if one else ""
            return ""
        extra = round((float(a.best_price) / float(b.best_price) - 1) * 100)
        if extra <= 0:
            return self.say(f"My pick: the {fast.label}. It's faster and doesn't cost more.", f"اختياري: {fast.label}، أسرع ولا يكلف أكثر.")
        diff = self.money(round(float(a.best_price) - float(b.best_price), 2))
        if extra <= lead * 1.1:
            return self.say(f"My pick: the {fast.label}. You pay {diff} more ({extra}%) and get your money's worth in speed.",
                            f"اختياري: {fast.label}. تدفع {diff} زيادة ({extra}%) مقابل سرعة تستحق.")
        return self.say(f"My pick for value: the {slow.label}. The {fast.label} costs {diff} more ({extra}%) for about {lead}% more speed.",
                        f"الأفضل قيمة: {slow.label}. أما {fast.label} فيكلف {diff} زيادة ({extra}%) مقابل حوالي {lead}% سرعة إضافية.")

    # ------------------------------------------------------------ compatibility
    def answer_compat(self) -> str:
        m = self.m
        cpu = next((x for x in m.models if x.kind == "cpu"), None)
        gpu = next((x for x in m.models if x.kind == "gpu"), None)
        board = next((x for x in m.models if x.kind == "chipset"), None)
        ddr = re.search(r"\bddr([345])\b", m.text)
        socket = re.search(r"\b(am[45])\b|\blga ?(\d{4})\b", m.text)
        yes, no = self.say("**Yes.** ", "**نعم.** "), self.say("**No.** ", "**لا.** ")
        out = []
        if cpu and cpu.socket and (board or socket):
            other = board.socket if board else (socket.group(1).upper() if socket.group(1) else f"LGA{socket.group(2)}")
            name = self.say(f"{board.label} boards", f"لوحات {board.label}") if board else other
            if cpu.socket == other:
                extra = self.say(f" On older boards you may need a BIOS update for a newer CPU." if other in ("AM4", "AM5", "LGA1700") else "",
                                 " قد تحتاج اللوحات القديمة إلى تحديث BIOS للمعالجات الأحدث." if other in ("AM4", "AM5", "LGA1700") else "")
                out.append(yes + self.say(f"The {cpu.label} and {name} both use socket {other}.{extra}", f"{cpu.label} و{name} يستخدمان نفس السوكيت {other}.{extra}"))
            else:
                good = sorted({p.specs["chipset"] for p in self.load("motherboard") if p.specs.get("socket") == cpu.socket and p.specs.get("chipset")})
                boards = self.say(f" Look for a {' / '.join(good[:4])} board." if good else "", f" ابحث عن لوحة {' / '.join(good[:4])}." if good else "")
                out.append(no + self.say(f"The {cpu.label} needs socket {cpu.socket}, but {name if board else 'that board'} {'use' if board else 'uses'} {other}.{boards}",
                                         f"{cpu.label} يحتاج سوكيت {cpu.socket} بينما {name} تستخدم {other}.{boards}"))
        chip = cpu or board
        if ddr and chip and chip.socket:
            kinds, wanted = memory_of(chip.socket), f"DDR{ddr.group(1)}"
            if wanted in kinds and len(kinds) == 1:
                out.append(yes + self.say(f"The {chip.label} uses {wanted}.", f"{chip.label} يستخدم {wanted}."))
            elif wanted in kinds:
                out.append(yes + self.say(f"The {chip.label} can use {wanted}, but check the board: {chip.socket} boards take either DDR4 or DDR5, not both.",
                                          f"{chip.label} يدعم {wanted}، لكن تأكد من اللوحة لأن لوحات {chip.socket} تدعم إما DDR4 أو DDR5."))
            else:
                out.append(no + self.say(f"The {chip.label} needs {kinds[0]} memory.", f"{chip.label} يحتاج رام {kinds[0]}."))
        if gpu and (cpu or not out):
            if cpu and cpu.score and gpu.score:
                asked = m.has(r"bottle ?neck|بوتل|عنق")
                yes, no = ("", "") if asked else (yes, no)
                if asked:
                    out.append(self.say("**Yes, clearly.**", "**نعم، بوضوح.**") if gpu.score > cpu.score * 1.05 else
                               (self.say("**A little.**", "**قليلاً.**") if gpu.score > cpu.score * 0.8 else self.say("**No.**", "**لا.**")))
                if gpu.score > cpu.score * 1.05:
                    out.append(self.say(f"They work together, but the {cpu.label} would hold the {gpu.label} back in many games. A card around the {self.card_for(cpu.score)} is a better match.",
                                        f"يعملان معاً، لكن {cpu.label} سيحدّ من أداء {gpu.label} في كثير من الألعاب. كرت بمستوى {self.card_for(cpu.score)} أنسب."))
                elif gpu.score > cpu.score * 0.8:
                    out.append(yes + self.say(f"They work together. At 1080p the {cpu.label} will limit the {gpu.label} a little; at 1440p and 4K you'll hardly notice.",
                                              f"يعملان معاً. على 1080p سيحدّ {cpu.label} قليلاً من {gpu.label}، وعلى 1440p و4K بالكاد تلاحظ."))
                else:
                    out.append(yes + self.say(f"The {cpu.label} is fast enough for the {gpu.label}, so there's no real bottleneck.",
                                              f"{cpu.label} سريع بما يكفي لـ{gpu.label} ولا يوجد بوتل نيك يُذكر."))
            else:
                out.append(self.say(f"The {gpu.label} fits any motherboard with a PCIe x16 slot, which is practically all of them.",
                                    f"{gpu.label} يركب على أي لوحة فيها فتحة PCIe x16، أي تقريباً كل اللوحات."))
            if gpu.watts:
                out.append(self.say(f"Two things to check: a power supply of about {psu_for(gpu)} W, and that the card's length fits your case.",
                                    f"تأكد من شيئين: مزود طاقة بقدرة {psu_for(gpu)} واط تقريباً، وأن طول الكرت يناسب الكيس."))
        if not out and chip and chip.socket:
            memory = self.say(" or ", " أو ").join(memory_of(chip.socket))
            out.append(self.say(f"The {chip.label} uses socket {chip.socket} and {memory} memory. Any motherboard and processor with that socket fit together.",
                                f"{chip.label} يستخدم سوكيت {chip.socket} ورام {memory}. أي لوحة ومعالج بنفس السوكيت متوافقان."))
        if not out:
            return self.one_model(m.models[0])
        out.append(self.say("You can check a whole parts list in the [PC Builder](/builder).", "يمكنك فحص كل القطع معاً في [صفحة التجميع](/builder)."))
        return "\n".join(out)

    def answer_psu_size(self) -> str:
        gpu = next((x for x in self.m.models if x.kind == "gpu"), None)
        cpu = next((x for x in self.m.models if x.kind == "cpu"), None)
        x = gpu or cpu
        if not x.watts:
            return self.say(f"I don't know how much power the {x.label} uses. The number is on its box or product page; add about 40% on top for the PC.",
                            f"لا أعرف استهلاك {x.label}. تجد الرقم على العلبة أو صفحة المنتج.")
        need = psu_for(gpu, cpu)
        lines = []
        load = BASE_SYSTEM_WATTS + (cpu.watts if cpu else 125) + (gpu.watts if gpu else 0)
        asked = re.search(r"(\d{3,4}) ?(?:w\b|watts?|واط)", self.m.text)
        parts = " + ".join(y.label for y in (cpu, gpu) if y)
        if asked:
            have = int(asked.group(1))
            if have >= need:
                lines.append(self.say(f"Yes, {have} W is enough for a PC with the {parts}; it draws about {load} W at full load.",
                                      f"نعم، {have} واط تكفي لجهاز فيه {parts}، فاستهلاكه حوالي {load} واط تحت الضغط."))
            elif have >= load * 1.15:
                lines.append(self.say(f"{have} W from a good brand will run a PC with the {parts} (about {load} W at full load), but {need} W leaves healthier headroom.",
                                      f"{have} واط من ماركة جيدة تشغّل جهازاً فيه {parts} (حوالي {load} واط)، لكن {need} واط أريح."))
            else:
                lines.append(self.say(f"No, {have} W is too tight for a PC with the {parts}; it can draw about {load} W. Get {need} W.",
                                      f"لا، {have} واط قليلة لجهاز فيه {parts} لأنه قد يستهلك حوالي {load} واط. اختر {need} واط."))
        else:
            lines.append(self.say(f"For a PC with the {parts}, get a power supply of about **{need} W** (it draws around {load} W at full load).",
                                  f"لجهاز فيه {parts} اختر مزود طاقة بقدرة **{need} واط** تقريباً (استهلاكه حوالي {load} واط تحت الضغط)."))
        units = [p for p in self.load("psu") if need <= (p.specs.get("wattage") or 0) <= need + 150 and p.brand in REPUTABLE_PSU_BRANDS
                 and EFFICIENCY_RANK.get(p.specs.get("efficiency"), 0) >= 1.5]
        if units:
            lines.append(self.say("Good ones in stock, cheapest first:", "خيارات جيدة متوفرة، الأرخص أولاً:"))
            lines += [self.line(p) for p in units[:3]]
        return "\n".join(lines)

    def answer_upgrade(self) -> str:
        old, money = self.ctx.models[0], self.ctx.money
        category = old.kind
        key = "score" if category == "gpu" else "gaming_score"
        if not old.score:
            return self.say(f"I have no performance data for the {old.label}. Tell me your budget and I'll show the best new ones.",
                            f"لا تتوفر لدي بيانات أداء لـ{old.label}. اكتب ميزانيتك وسأعرض أفضل الخيارات.")
        pool = [p for p in self.load(category) if (p.specs.get(key) or 0) >= old.score * (1.3 if category == "gpu" else 1.12)
                and (not money.high or p.best_price <= money.high)]
        if category == "cpu":
            pool = [p for p in pool if p.specs.get("socket") == old.socket]
        if not pool:
            if category == "cpu":
                return self.say(f"There's no clearly faster processor in stock for your {old.socket} motherboard{self.limit_text()}. "
                                "A real step up means a new processor, motherboard and probably RAM.",
                                f"لا يوجد معالج أسرع بوضوح متوفر للوحتك ({old.socket}){self.limit_text()}. الترقية الحقيقية تعني معالجاً ولوحة ورام جديدة.")
            return self.say(f"Nothing in stock{self.limit_text()} is clearly faster than your {old.label}. A higher budget or a used card would make sense.",
                            f"لا يوجد كرت متوفر{self.limit_text()} أسرع بوضوح من {old.label}. زيادة الميزانية أو كرت مستعمل قد يكون أفضل.")
        ranked = self.distinct(sorted(pool, key=lambda p: (-p.specs[key], p.best_price)), 99)
        picks = ranked[:4] if money.high else ranked[-4:][::-1]
        lines = [self.say(f"Upgrades from your {old.label}{self.limit_text()}:", f"ترقيات من {old.label}{self.limit_text()}:")]
        for p in picks:
            gain = p.specs[key] / old.score
            speed = self.say(f"**{gain:.1f}x as fast:** " if gain >= 1.95 else f"**+{round((gain - 1) * 100)}%:** ",
                             f"**أسرع {gain:.1f} مرة:** " if gain >= 1.95 else f"**+{round((gain - 1) * 100)}%:** ")
            lines.append(self.line(p, speed))
        if category == "gpu":
            lines.append(self.say("Check that your power supply is strong enough and that your processor isn't much older than the card.",
                                  "تأكد أن مزود الطاقة كافٍ وأن المعالج ليس أقدم بكثير من الكرت."))
        else:
            lines.append(self.say(f"These fit your {old.socket} board, but update its BIOS first.", f"هذه تركب على لوحتك ({old.socket})، لكن حدّث الـBIOS أولاً."))
        return "\n".join(lines)

    # ------------------------------------------------------------ whole PCs
    def answer_build(self) -> str:
        ctx = self.ctx
        assumed = []
        if ctx.budget is None:  # they only named a graphics card
            card = next((p for p in self.load("gpu") if self.matches(p, "model", [ctx.gpu_model])), None)
            if card is None:
                return self.one_model(ctx.gpu_model) + "\n" + self.answer_ask()
            ctx.budget = _round5(float(card.best_price) / 0.42)
            assumed.append(self.say(f"You didn't give a budget, so I used about {self.money(ctx.budget)}, which suits the {ctx.gpu_model.label}.",
                                    f"لم تذكر ميزانية، فاعتمدت {self.money(ctx.budget)} تقريباً لأنها تناسب {ctx.gpu_model.label}."))
        use = ctx.use_case or "gaming"
        if self.m.money.usd:
            assumed.append(self.say(f"I converted ${self.m.money.usd:,.0f} to about {self.money(self.m.money.high or self.m.money.low)}.",
                                    f"حوّلت {self.m.money.usd:,.0f} دولار إلى حوالي {self.money(self.m.money.high or self.m.money.low)}."))
        if not ctx.use_case:
            assumed.append(self.say("I assumed it's for gaming; tell me if it's for something else.", "افترضت أن الجهاز للألعاب، أخبرني إذا كان لاستخدام آخر."))
        extras = self.pick_extras()
        rest = ctx.budget - sum(float(p.best_price) for p in extras)
        tool_recommend_build(self.db, self.state, {
            "budget": rest, "use_case": use, "resolution": ctx.resolution, "owned": ctx.owned,
            "cpu_brand": ctx.cpu_brand, "gpu_brand": ctx.gpu_brand,
            "gpu_model": ctx.gpu_model.label if ctx.gpu_model else None, "cpu_model": ctx.cpu_model.label if ctx.cpu_model else None,
        })
        rec = self.state.build
        if not rec.parts:
            return self.say("I couldn't put a build together from what's in stock right now. Try again after the next price update.",
                            "لم أستطع تجميع جهاز من القطع المتوفرة حالياً. جرّب مرة أخرى بعد تحديث الأسعار.")
        total = rec.total_price + sum(float(p.best_price) for p in extras)
        over = total > ctx.budget + 1
        label = AR_FOR_USE[use] if self.ar else USE_LABEL[use]
        lines = []
        if ctx.change == "cheaper" and not over:
            lines.append(self.say(f"Here's a cheaper version for {self.money(total)}:", f"هذه نسخة أرخص بمجموع {self.money(total)}:"))
        elif ctx.change == "better":
            lines.append(self.say(f"With about 25% more budget ({self.money(ctx.budget)}) you get this, total {self.money(total)}:",
                                  f"بزيادة 25% تقريباً على الميزانية ({self.money(ctx.budget)}) تحصل على هذه التجميعة، المجموع {self.money(total)}:"))
        elif over:
            lines.append(self.say(f"{self.money(ctx.budget)} is not enough for a new {label} PC with what's in stock today. "
                                  f"The cheapest sensible one costs {self.money(total)}:",
                                  f"{self.money(ctx.budget)} لا تكفي اليوم لجهاز جديد {label} من القطع المتوفرة. أرخص تجميعة معقولة تكلف {self.money(total)}:"))
        else:
            lines.append(self.say(f"Here's a {label} PC for your {self.money(ctx.budget)} budget, total {self.money(total)}:",
                                  f"هذه تجميعة {label} بميزانية {self.money(ctx.budget)}، المجموع {self.money(total)}:"))
        for part in rec.parts:
            lines.append(self.line(self.state.products[part.product.id], f"**{self.name(part.category)}:** " if self.ar
                                   else f"**{CATEGORIES[part.category]['singular']}:** "))
        for p in extras:
            lines.append(self.line(p, f"**{self.name(p.category)}:** " if self.ar else f"**{CATEGORIES[p.category]['singular']}:** "))
        missing = [c for c in ctx.extras if c not in {p.category for p in extras}]
        lines += self.build_notes(rec, over, assumed, use, missing)
        return "\n".join(lines)

    def build_notes(self, rec, over: bool, assumed: list[str], use: str, missing: list[str]) -> list[str]:
        ctx, out = self.ctx, []
        if ctx.owned:
            names = self.say(", ", "، ").join(self.name(c) for c in ctx.owned)
            out.append(self.say(f"Not included because you already have it: {names}.", f"لم أضف ما هو موجود عندك: {names}."))
        if over and ctx.gpu_brand:
            card = next((p.product for p in rec.parts if p.category == "gpu"), None)
            if card:
                brand, other = ("AMD", "NVIDIA") if ctx.gpu_brand == "amd" else ("NVIDIA", "AMD")
                out.append(self.say(f"The reason is the card: the cheapest suitable {brand} card in stock costs {self.money(card.best_price)}. "
                                    f"Say \"use {other}\" to see if that fits better.",
                                    f"السبب هو الكرت: أرخص كرت {brand} مناسب ومتوفر سعره {self.money(card.best_price)}. اكتب \"استخدم {other}\" لنرى إن كان أنسب."))
        if errors := [i.message for i in rec.issues if i.level == "error"]:
            out.append(self.say("Warning: ", "تنبيه: ") + " ".join(errors))
        elif not ctx.owned:
            out.append(self.say("All parts are compatible with each other.", "كل القطع متوافقة مع بعضها."))
        for wanted, category, spec in ((ctx.gpu_model, "gpu", "chip"), (ctx.cpu_model, "cpu", "model")):
            got = next((p.product for p in rec.parts if p.category == category), None)
            if wanted and got and str(got.specs.get(spec, "")).lower() != wanted.label.lower():
                out.append(self.say(f"The {wanted.label} is not in stock, so I used the closest fit.", f"{wanted.label} غير متوفر، فاستخدمت الأقرب."))
        if ctx.gpu_brand and "gpu" not in {p.category for p in rec.parts} and "gpu" not in ctx.owned and use != "office":
            out.append(self.say(f"No suitable {ctx.gpu_brand.upper()} graphics card is in stock, so this list has none.",
                                f"لا يوجد كرت شاشة مناسب من {ctx.gpu_brand.upper()} متوفر حالياً، فالقائمة بدون كرت."))
        if "gpu" in ctx.owned:
            out.append(self.say("I sized the power supply for a card that uses about 200 W, so check what yours needs.",
                                "اخترت مزود الطاقة لكرت يستهلك حوالي 200 واط، فتأكد من احتياج كرتك."))
        if ctx.extras and len(missing) < len(ctx.extras):
            out.append(self.say("The accessories are part of the same budget.", "الملحقات محسوبة ضمن نفس الميزانية."))
        card = next((p.product for p in rec.parts if p.category == "gpu"), None)
        if card and ctx.resolution and use in ("gaming", "streaming"):
            name, score = ctx.resolution.upper() if ctx.resolution == "4k" else ctx.resolution, card.specs.get("score") or 0
            if score >= SCORE_FOR[ctx.resolution]:
                out.append(self.say(f"The {card.specs.get('chip')} is a good fit for {name}.", f"كرت {card.specs.get('chip')} مناسب لدقة {name}."))
            else:
                out.append(self.say(f"For {name} you'd have to lower the settings in newer games with the {card.specs.get('chip')}; a higher budget helps most there.",
                                    f"على دقة {name} ستحتاج لتخفيف الإعدادات في الألعاب الجديدة مع {card.specs.get('chip')}، وزيادة الميزانية تفيد هنا أكثر شيء."))
        if missing:
            names = self.say(", ", "، ").join(self.name(c) for c in missing)
            out.append(self.say(f"The budget has no room for: {names}.", f"الميزانية لا تتسع لـ: {names}."))
        out += assumed
        if over:
            out.append(self.say("To get closer to your budget, look at [used parts](/marketplace), or reuse a case, SSD or power supply if you have one.",
                                "للاقتراب من ميزانيتك تصفح [القطع المستعملة](/marketplace) أو استخدم كيساً أو SSD أو مزود طاقة عندك."))
        else:
            out.append(self.say("You can swap any part in the PC Builder, or tell me what to change (\"cheaper\", \"AMD card\", \"add a monitor\").",
                                "يمكنك تبديل أي قطعة في صفحة التجميع، أو اكتب لي ما تريد تغييره (\"أرخص\"، \"كرت AMD\"، \"ضيف شاشة\")."))
        return out

    def pick_extras(self) -> list[Product]:
        """Monitor, keyboard... to go with the PC, each within its share of the budget."""
        picks = []
        gaming = (self.ctx.use_case or "gaming") in ("gaming", "streaming")
        for category in self.ctx.extras:
            cap = max(self.ctx.budget * EXTRA_SHARE[category], 0)
            pool = [p for p in self.load(category) if category != "monitor" or float((p.specs or {}).get("size_in") or 0) >= 21]
            if gaming:
                pool = [p for p in pool if ((p.specs or {}).get("refresh_hz") or 0) >= 100 or p.specs.get("gaming")] or pool
            within = [p for p in pool if p.best_price <= cap]
            if within:
                picks.append(max(within, key=lambda p: (self.metric(p), -p.best_price)))
            elif pool and pool[0].best_price <= self.ctx.budget * 0.25:
                picks.append(pool[0])
        return picks

    def answer_about_build(self) -> str:
        """Questions about the build we just showed: why, how many watts, does it fit, can it run..."""
        ctx = self.ctx
        self.ctx.change = ""
        intro = self.answer_build()
        rec = self.state.build
        if rec is None or not rec.parts:
            return intro
        self.state.build, self.state.products = None, {}
        if self.m.has(WATTS + r"|\bpower\b"):
            return self.say(f"That build draws about {rec.estimated_wattage} W at full load; I'd use a power supply of at least {rec.recommended_psu_w} W, "
                            "and the one in the list covers that.",
                            f"تستهلك التجميعة حوالي {rec.estimated_wattage} واط تحت الضغط، وأنصح بمزود طاقة {rec.recommended_psu_w} واط على الأقل، والموجود في القائمة يغطي ذلك.")
        if self.m.has(COMPAT):
            errors = [i.message for i in rec.issues if i.level in ("error", "warning")]
            if errors:
                return self.say("Check this: ", "انتبه: ") + " ".join(errors)
            return self.say("Yes. The processor matches the motherboard's socket, the RAM type fits the board, the board fits the case and the power supply is "
                            "strong enough. Only the graphics card's length still needs a look on the case's page.",
                            "نعم. المعالج يطابق سوكيت اللوحة، ونوع الرام مناسب، واللوحة تركب في الكيس، ومزود الطاقة كافٍ. بقي فقط التأكد من طول كرت الشاشة في صفحة الكيس.")
        if self.m.has(r"total|how much|قديش|المجموع"):
            return self.say(f"The build comes to {self.money(rec.total_price)}.", f"مجموع التجميعة {self.money(rec.total_price)}.")
        card = next((p.product for p in rec.parts if p.category == "gpu"), None)
        if self.m.has(WHY) or card is None:
            if self.ar:
                return "وزّعت الميزانية حسب استخدامك: أكبر حصة للقطعة الأهم (كرت الشاشة للألعاب، والمعالج للعمل)، ثم اخترت أرخص قطع متوافقة وموثوقة لباقي الجهاز."
            return "Here's why I picked each part:\n" + "\n".join(f"- **{CATEGORIES[p.category]['singular']}:** {p.reason}" for p in rec.parts if p.reason)
        if self.m.resolution:
            self.ctx.shown = [card.id]
            return self.answer_rate_shown()
        model = next((k for k in GPUS if Model("gpu", k).label == card.specs.get("chip")), None)
        chip = Model("gpu", model) if model else None
        if chip is None:
            return self.answer_other()
        return self.say(f"Its graphics card is the {chip.label}. ", f"كرت الشاشة فيها هو {chip.label}. ") + self.verdict(chip)

    # ------------------------------------------------------------ "logitech g502", "samsung 990 pro"
    def search_by_name(self, categories: list[str] | None = None) -> str | None:
        """Look for an exact product name in the message. Common words are ignored; at least one word
        must look like a model ("g502", "990") and every rare word has to match."""
        words = [w for w in re.findall(r"[a-z0-9][a-z0-9.+-]*", self.m.text) if w not in STOP_WORDS and not SPEC_WORD.fullmatch(w)]
        money = {f"{v:g}" for v in (self.m.money.low, self.m.money.high) if v is not None}
        words = [w for w in dict.fromkeys(words) if w not in money]
        brand = find_brand(self.m.text, "mouse")
        if not brand:
            words = [w for w in words if not w.isdigit()]  # "990" alone could be anything
        if not any(re.search(r"\d", w) and len(w) >= 2 for w in words) and not (brand and words):
            return None
        stmt = select(Product.id, Product.name, Product.in_stock, Product.best_price).where(Product.offer_count > 0)
        if categories:
            stmt = stmt.where(Product.category.in_(categories))
        rows = [(i, set(re.findall(r"[a-z0-9][a-z0-9.+-]*", name.lower())), stock, price) for i, name, stock, price in self.db.execute(stmt)]
        frequency = Counter(w for _, tokens, _, _ in rows for w in tokens)
        known = [w for w in words if frequency[w]]
        rare = [w for w in known if frequency[w] <= max(40, len(rows) * 0.02)]
        if not rare or not any(re.search(r"\d", w) for w in rare) and not brand:
            return None
        weight = {w: math.log(len(rows) / frequency[w]) + 0.1 for w in known}
        total = sum(weight.values())
        scored = [(sum(weight[w] for w in known if w in tokens) / total, stock, -float(price or 1e9), i)
                  for i, tokens, stock, price in rows if any(w in tokens for w in rare)]
        best = [x for x in sorted(scored, reverse=True) if x[0] >= 0.8][:4]
        if not best:
            return None
        products = {p.id: p for p in self.db.scalars(select(Product).where(Product.id.in_([x[3] for x in best])).options(selectinload(Product.best_store)))}
        items = [products[x[3]] for x in best if x[0] >= best[0][0] - 0.12]
        stocked = [p for p in items if p.in_stock]
        head = (self.say("Here's what I found:", "هذا ما وجدته:") if stocked
                else self.say("I found it, but no store has it in stock right now:", "وجدته، لكنه غير متوفر حالياً في أي متجر:"))
        return "\n".join([head] + [self.line(p) for p in (stocked or items)])

    def reply(self, intent: str) -> str:
        return getattr(self, f"answer_{intent}")()


STOP_WORDS = set("""a an the i im i'm you we it is are was be do does did can could should would will shall me my your this that these those
of on in at to for from with without and or not no yes than then as by if so but about there here have has had get got want need like please pls
find show give tell list search buy sell price prices cost much many how what which where when who why any some good best better cheap cheaper
cheapest expensive under over below above around between max budget jod jd dinar dinars available stock store stores new used gaming game games pc
computer laptop part parts component one ones card cards graphics monitor screen mouse mice keyboard keyboards headset headphones ram memory ssd hdd
nvme case cooler psu power supply motherboard processor cpu gpu wireless wired mechanical black white rgb inch pro plus max ultra mini lite""".split())
SPEC_WORD = re.compile(r"\d{1,2}|\d+(?:\.\d+)?(?:gb|tb|hz|w|mm|mhz|ms|dpi|k|p|inch|in|%|x)|ddr[345]|usb|hdmi|\d+-\d+")


def category_keeps(category: str, key: str) -> bool:
    """May this wish be dropped when nothing matches? Sizes and types of RAM/SSD are the point of the question."""
    return not (category == "ram" and key == "capacity_gb")


def memory_of(socket: str) -> list[str]:
    if socket in ("AM4", "LGA1200", "LGA1151"):
        return ["DDR4"]
    return ["DDR4", "DDR5"] if socket == "LGA1700" else ["DDR5"]


def psu_for(gpu: Model | None, cpu: Model | None = None) -> int:
    """PSU size for a PC with this card/processor (125 W for an unknown processor), as in the builder."""
    if gpu is not None and gpu.kind == "cpu":
        gpu, cpu = None, gpu
    return recommended_psu_watts(BASE_SYSTEM_WATTS + (cpu.watts if cpu and cpu.watts else 125) + (gpu.watts if gpu and gpu.watts else 0))


_TOTAL = re.compile(r"(?:total|costs|for|المجموع|بمجموع|تكلف) ([\d,]+(?:\.\d+)?) (?:JOD|دينار)")


def run_offline(db: Session, messages: list[ChatMessage]) -> ChatOut:
    ctx, intent, message = Context(), "help", read_message("help")
    for m in messages:
        if m.role == "user":
            message = read_message(m.content)
            intent = understand(ctx, message)
            continue
        ctx.shown = [int(i) for i in dict.fromkeys(PRODUCT_REF.findall(m.content))]
        if ctx.topic == "build" and (found := _TOTAL.findall(m.content.split("\n", 1)[0])):
            ctx.last_total = float(found[-1].replace(",", ""))
    assistant = Assistant(db, ctx, message)
    return finish(assistant.reply(intent), assistant.state, "offline")
