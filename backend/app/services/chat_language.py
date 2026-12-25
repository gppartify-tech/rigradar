"""Understanding a chat message without AI: English and Arabic (Jordanian dialect included).

read_message() turns one message into a `Message` (which parts, models, money, purpose it mentions).
chat_offline.py then decides what the user wants and answers.

All patterns are matched against normalise(text): lower case, Western digits, and Arabic letters
folded to one form (أ إ آ -> ا, ة -> ه, ى -> ي), so every word has to be written here only once.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.constants import ACCESSORY_SLUGS, CATEGORY_SLUGS
from app.data.specs_db import CHIPSET_SOCKET, CPUS, GPUS
from app.scraping.accessories import detect_accessory_brand
from app.scraping.normalize import pretty_chip, pretty_cpu

_ARABIC = re.compile(r"[؀-ۿ]")
_FOLD = str.maketrans({**dict(zip("٠١٢٣٤٥٦٧٨٩", "0123456789", strict=True)),
                       "أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي", "ـ": None,
                       "،": ",", "؟": "?", "؛": ";", "’": "'", "‘": "'", "“": '"', "”": '"', "″": '"'})


def is_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def normalise(text: str) -> str:
    t = re.sub(r"[ً-ْ]", "", text).translate(_FOLD).lower()
    return re.sub(r"\s+", " ", t).strip()


# --------------------------------------------------------------------------- categories
# Order matters: "cpu cooler" is a cooler, "graphics card" (كرت شاشه) is not a screen (شاشه).
_CATEGORY_WORDS: list[tuple[str, str]] = [
    ("cooler", r"(?:cpu |processor |water |liquid |air )?cool(?:er|ers|ing)\b|\baio\b|heat ?sink|\bcase fans?\b|\bfans?\b|مبرد|تبريد|مراوح|مروحه"),
    ("gpu", r"\bgpus?\b|graphics?(?: ?cards?)?\b|video ?cards?|\bvga\b|\bgeforce\b|\bradeon\b|(?:كروت|كرت|كارت|كرتات)(?: (?:ال)?شاش(?:ه|ات))?"),
    ("keyboard", r"\bkey ?boards?\b|\bkeeb|كيبورد|لوحه (?:ال)?مفاتيح"),
    ("motherboard", r"\bmother ?boards?\b|\bmain ?boards?\b|\bmobo\b|\bboards?\b|م[اذ]+ر ?بورد|مذربورد|مازربورد|بورد[هات]*|اللوحه الام|لوحه ام"),
    ("monitor", r"\bmonitors?\b|\bscreens?\b|\bdisplays?\b|شاش(?:ه|ات)|مونيتور"),
    ("mouse", r"\bmouse(?! ?(?:pad|mat))\b|\bmice\b|\bmouses\b|ماوس|فاره"),
    ("headset", r"\bhead ?(?:sets?|phones?)\b|سماع(?:ه|ات)|هيدسيت|هيدفون"),
    ("cpu", r"\bcpus?\b|\bprocess?ors?\b|\bryzen\b|\bcore (?:ultra|i[3579])\b|معالج(?:ات)?|بروسي?سور"),
    ("ram", r"\brams?\b|\bmemory\b|\bddr[45]\b|رام(?:ات)?\b|الرام|ذاكر[هات]*"),
    ("storage", r"\bssds?\b|\bnvme\b|\bm\.?2\b|\bhdds?\b|\bstorage\b|\bhard ?(?:drives?|disks?)\b|هارد|تخزين|اس اس دي"),
    ("psu", r"\bpsus?\b|\bpower ?suppl(?:y|ies)\b|باور|مزود (?:ال)?طاقه"),
    ("case", r"\bcases?\b(?! of)|\bchassis\b|\btowers?\b|كيس(?:ه|ات)?|صندوق"),
]
_CATEGORY_RES = [(slug, re.compile(pat)) for slug, pat in _CATEGORY_WORDS]


def find_categories(t: str) -> list[str]:
    """Categories in the order they are mentioned."""
    found: dict[str, int] = {}
    for slug, regex in _CATEGORY_RES:
        while m := regex.search(t):
            if not m.group():
                break
            found[slug] = min(found.get(slug, len(t)), m.start())
            t = t[: m.start()] + "\0" * (m.end() - m.start()) + t[m.end():]  # used up: not a second category
    return sorted(found, key=found.get)


# --------------------------------------------------------------------------- models
@dataclass(frozen=True)
class Model:
    kind: str  # gpu | cpu | chipset
    key: str  # as in specs_db: "rtx 5060 ti", "ryzen 5 7600", "b650"

    @property
    def label(self) -> str:
        return {"gpu": pretty_chip, "cpu": pretty_cpu}.get(self.kind, str.upper)(self.key)

    @property
    def score(self) -> float | None:
        """Gaming performance index."""
        if self.kind == "gpu":
            return GPUS[self.key][2] if self.key in GPUS else None
        return CPUS[self.key][6] if self.kind == "cpu" and self.key in CPUS else None

    @property
    def watts(self) -> int | None:
        if self.kind == "gpu":
            return GPUS[self.key][1] if self.key in GPUS else None
        return CPUS[self.key][3] if self.kind == "cpu" and self.key in CPUS else None

    @property
    def socket(self) -> str | None:
        if self.kind == "chipset":
            return CHIPSET_SOCKET[self.key]
        return CPUS[self.key][4] if self.kind == "cpu" and self.key in CPUS else None


_GPU = re.compile(r"(?<![a-z0-9])(rtx|gtx|gt|rx|arc)\s*-?\s*([ab]?\d{3,4})\s*-?\s*(ti\s*super|ti|super|xtx|xt|gre)?(?![a-z0-9])")
_RYZEN = re.compile(r"(?:ryzen|رايزن|(?<![a-z0-9])r(?=[3579]))\s*([3579])?\s*-?\s*(\d{4})\s*(x3d2|x3d|xt|x|gt|g|f)?(?![a-z0-9])")
_CORE = re.compile(r"(?<![a-z0-9])(?:core\s*)?i([3579])\s*-?\s*(\d{4,5})\s*(kf|ks|k|f)?(?![a-z0-9])")
_ULTRA = re.compile(r"ultra\s*([3579])\s*-?\s*(\d{3})\s*(kf|k|f)?(\s*plus)?(?![a-z0-9])")
_BARE = re.compile(r"(?<![a-z0-9.#])(\d{3,5})\s?(ti\s*super|ti|super|xtx|xt|gre|x3d2|x3d|kf|ks|k|gt|g|f|x)?(?![a-z0-9%]|\s*(?:jod|jd|dinar|دينار|usd|\$|hz|mhz|w\b|gb))")
_CHIPSET = re.compile(r"(?<![a-z0-9])([abhxzw]\d{3}e?)m?i?(?![a-z0-9])")
# "5070 ti" / "7800x3d" / "14400f" without the family name in front
_GPU_BY_NUMBER = {key.split(" ", 1)[1]: key for key in GPUS}
_CPU_BY_NUMBER = {re.split(r"[ -]", key, maxsplit=2)[2]: key for key in CPUS if key.startswith(("ryzen", "core i"))}


def find_models(t: str) -> list[Model]:
    return _scan_models(t)[0]


def _scan_models(t: str) -> tuple[list[Model], str]:
    """The models in the text, and the text with those models blanked out (so 5070 is not read as money)."""
    found: list[tuple[int, Model]] = []
    used = t

    def add(m: re.Match, kind: str, key: str) -> None:
        nonlocal used
        found.append((m.start(), Model(kind, key)))
        used = used[: m.start()] + "\0" * (m.end() - m.start()) + used[m.end():]

    for m in _GPU.finditer(t):
        suffix = re.sub(r"\s+", " ", m.group(3) or "")
        add(m, "gpu", f"{m.group(1)} {m.group(2)}{' ' + suffix if suffix else ''}")
    for m in _ULTRA.finditer(used):
        key = f"core ultra {m.group(1)} {m.group(2)}{m.group(3) or ''}{' plus' if m.group(4) else ''}"
        if key not in CPUS and f"{key} plus" in CPUS:
            key = f"{key} plus"
        add(m, "cpu", key)
    for m in _RYZEN.finditer(used):
        number = f"{m.group(2)}{m.group(3) or ''}"
        add(m, "cpu", _CPU_BY_NUMBER.get(number) or f"ryzen {m.group(1) or '5'} {number}")
    for m in _CORE.finditer(used):
        add(m, "cpu", f"core i{m.group(1)}-{m.group(2)}{(m.group(3) or '').replace('ks', 'k')}")
    for m in _CHIPSET.finditer(used):
        if m.group(1) in CHIPSET_SOCKET:
            add(m, "chipset", m.group(1))

    kinds = {model.kind for _, model in found}
    about_gpu = "gpu" in kinds or bool(re.search(r"\bgpu|graphic|كرت|nvidia|radeon", t))
    about_cpu = "cpu" in kinds or bool(re.search(r"\bcpu|process|معالج|ryzen|intel", t))
    for m in _BARE.finditer(used):
        if re.search(r"(?:budget|spend|ميزاني\w*)\D{0,15}$", used[: m.start()]):
            continue
        suffix = re.sub(r"\s+", " ", m.group(2) or "")
        gpu = _GPU_BY_NUMBER.get(f"{m.group(1)} {suffix}".strip())
        cpu = _CPU_BY_NUMBER.get(f"{m.group(1)}{suffix}")
        # A bare "7600" only counts when the message is about that kind of part. "5070" is always the
        # graphics card: nobody has a budget of exactly 5070 JOD.
        card_number = int(m.group(1)) >= 2000 and int(m.group(1)) % 100 != 0
        if gpu and (suffix or about_gpu or card_number) and not (cpu and about_cpu and not about_gpu):
            add(m, "gpu", gpu)
        elif cpu and (suffix or about_cpu):
            add(m, "cpu", cpu)
    ordered = [model for _, model in sorted(found, key=lambda f: f[0])]
    return list(dict.fromkeys(ordered)), used.replace("\0", "~")


# --------------------------------------------------------------------------- money
USD_TO_JOD = 0.709
_MONEY = r"(?:jods?|jds?|jd's|dinars?|دينار|دنانير|دينارا|د\.ا|ليره|نيره)"
_USD = r"(?:usd|us ?dollars?|dollars?|\$|دولار)"
# Numbers with a unit are specs, not money.
_SPEC_NUMBERS = re.compile(
    r"\d+(?:\.\d+)?\s?-?(?:gb|tb|mb|g\b|t\b|hz|mhz|ghz|mt/?s|w\b|watts?|واط|mm|cm|ms|dpi|fps|bit|%|\"|''|inch(?:es)?|in\b|بوصه|انش|"
    r"هيرتز|هرتز|جيجا|جيغا|تيرا|كيلو|cores?|threads?|p\b|k dpi|years?|months?|سنه|سنوات|شهر)"
    r"|\b(?:ddr|gta|cs|ps|xbox|gen|pcie|usb|windows|win|fifa|fc|cod|bo|warzone|part|v|n)\s?\d{1,3}\b|\d+\s?[x×]\s?\d+|\b202[0-9]\b(?!\s*" + _MONEY + ")"
)
# "samsung 990 pro", "kraken 360", "level 100": part of a name, unless a currency says otherwise.
_NAME_NUMBERS = re.compile(
    r"\b\d{2,4} (?=(?:pro|evo|qvo|max|plus|ultra|hero|lite|mini|air|series|gold|bronze|platinum)\b)|"
    r"(?<=samsung )\d+|(?<=kingston )\d+|(?<=corsair )\d+|(?<=nzxt )\d+|(?<=logitech )\d+|"
    r"(?:cooler|liquid|aio|radiator|kraken|glacier|مبرد|تبريد)\D{0,12}(?:120|240|280|360|420)\b|\b(?:120|240|280|360|420) ?(?:aio|liquid|cooler|radiator|rad\b|مبرد)"
)
_NUM = r"(\d+(?:\.\d+)?)\s*(k\b|الف)?"


@dataclass
class Money:
    low: float | None = None
    high: float | None = None
    approx: bool = False  # "around 200"
    usd: float | None = None  # the amount in dollars, when they wrote dollars

    def __bool__(self) -> bool:
        return self.low is not None or self.high is not None


def find_money(t: str) -> Money:
    money = _find_money(_scan_models(t)[1])
    if money and re.search(_USD, t) and not re.search(_MONEY, t):
        money.usd = money.high or money.low
        money.low, money.high = (v and float(round(v * USD_TO_JOD)) for v in (money.low, money.high))
    return money


def _find_money(t: str) -> Money:
    t = re.sub(r"\b(?:what|how) about\b|شو عن", " ", t)  # "what about 200?" is not "about 200"
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"(\d)\s*(?:to|-|–|الي|ل)\s*(\d+)\s*(k?)\s*(?=" + _MONEY + ")", r"\1 to \2\3 ", t)
    # "4k" / "2k" are resolutions unless money is meant: "budget 2k", "2k jod"
    t = re.sub(r"(?<![\d.])([248])k\b(?!\s*" + _MONEY + r"|\s*budget)", lambda m: m.group() if re.search(
        r"(?:budget|spend|have|ميزاني\w*|معي)\D{0,12}$", t[: m.start()]) else " ", t)
    with_currency = re.search(_NUM + r"\s*(?:" + _MONEY + "|" + _USD + ")|(?:" + _MONEY + r"|\$)\s*" + _NUM, t)
    t = _SPEC_NUMBERS.sub(" ~ ", t)
    def value(number: str, thousand: str | None) -> float:
        return float(number) * (1000 if thousand else 1)

    if m := re.search(r"(?:between|from|بين|من)\s*" + _NUM + r"\s*(?:" + _MONEY + r")?\s*(?:and|to|-|و|الي|ل)\s*" + _NUM, t) or re.search(_NUM + r"\s+to\s+" + _NUM, t):
        a, b = value(m.group(1), m.group(2) or m.group(4)), value(m.group(3), m.group(4))
        if a < b:
            return Money(a, b)
    if m := re.search(r"(?:over|above|more than|at least|minimum|starting at|اكثر من|فوق|علي الاقل)\s*(?:of\s*)?(?:jod|\$)?\s*" + _NUM, t):
        return Money(low=value(*m.groups()))
    if m := re.search(r"(?:under|below|less than|cheaper than|up to|max(?:imum)?(?: of)?|within|at most|not more than|"
                      r"اقل من|تحت|حد اقصي|بحد اقصي|لحد|ارخص من|ما يزيد عن)\s*(?:jod|\$)?\s*" + _NUM, t):
        return Money(high=value(*m.groups()))
    if m := re.search(r"(?:around|about|approx\w*|roughly|~|حوالي|بحدود|حدود|تقريبا)\s*(?:jod|\$)?\s*" + _NUM, t):
        return Money(high=value(*m.groups()), approx=True)
    if m := re.search(r"(?:budget|spend|ميزاني\w*)\D{0,20}" + _NUM, t):
        return Money(high=value(*m.groups()))
    if with_currency:
        g = with_currency.groups()
        return Money(high=value(g[0] or g[2], g[1] or g[3]))
    t = _NAME_NUMBERS.sub(" ~ ", t)
    bare = [value(n, k) for n, k in re.findall(r"(?<![\w.])" + _NUM + r"(?![\w.]*\w)", t)]
    bare = [b for b in bare if 10 <= b <= 20000]
    return Money(high=bare[-1]) if bare else Money()


# --------------------------------------------------------------------------- purpose
USE_CASE_WORDS = {  # first match wins
    "workstation": r"\bai\b|machine learning|deep learning|\bml\b|\bllms?\b|\bcad\b|autocad|solidworks|\brevit\b|workstation|data science|ذكاء اصطناعي|محطه عمل|اوتوكاد|هندس",
    "creator": r"\bedit|premiere|davinci|after effects|\brender|blender|\b3d\b(?! ?print)|graphic design|\bdesign(?:er|ing)?\b|photoshop|illustrator|photograph|مونتاج|تصميم|رندر|فوتوشوب|مصمم",
    "streaming": r"\bstream(?:er|ing)?\b|twitch|\bobs\b|بث|ستريم",
    "gaming": r"\bgam(?:e|es|er|in|ing)\b|\bgamin?g?\b|\bfps\b|valorant|fortnite|\bcs ?2\b|counter.?strike|\bpubg\b|warzone|\bgta\b|call of duty|\bcod\b|"
              r"minecraft|roblox|league of legends|\blol\b|dota|elden ring|cyberpunk|red dead|\bfifa\b|\bfc ?2\d\b|apex|overwatch|rocket league|\bplay\b|"
              r"العاب|قيم[نز]|جيم[نز]|قيمنق|جيمنج|جيمنغ|كيمنغ|فالورانت|ببجي|فورتنايت|العب|لعب|لالعاب",
    "office": r"\boffice\b|\bstudy|\bstudent|\bschool|\buniversit|\bbrows|\bprogramm|\bcoding\b|\bcode\b|\bexcel\b|\bword\b|\b(?:for|my|at) work\b|\bwork(?:ing)? (?:pc|computer|from home)\b|\bhome use\b|\bemail|مكتب|دراس|برمج|جامع|مدرس|تصفح|شغل عادي",
}


def find_use_case(t: str) -> str | None:
    return next((use for use, pattern in USE_CASE_WORDS.items() if re.search(pattern, t)), None)


def find_resolution(t: str) -> str | None:
    if re.search(r"(?<![\d.])4k\b|(?<!\d)2160(?!\d)|\buhd\b|فور كي", t):
        return "4k"
    if re.search(r"(?<!\d)1440(?!\d)p?|(?<![\d.])2k\b|\bw?qhd\b|تو كي", t):
        return "1440p"
    if re.search(r"(?<!\d)1080(?!\d)p?|full ?hd|\bfhd\b|فل اتش دي", t):
        return "1080p"
    return None


# --------------------------------------------------------------------------- what the user already has
_OWNED = re.compile(
    r"(?:(?<!don't )(?<!dont )(?<!not )\b(?:already (?:have|own|got|bought)|have got|have|own|i've got|i've|got)\b|\bkeep(?:ing)?\b|\breus(?:e|ing)\b|"
    r"\bwithout\b|\b(?:no|don't|dont|do not) need(?: for)?\b|\bexcept\b|\bexcluding\b|"
    r"عندي|لدي|موجود عندي|بدون|من غير|ما بدي|لا احتاج|مش محتاج|ما بحتاج|باستثناء)(?P<rest>[^.;!?]*)"
)
_OWNED_END = re.compile(
    r"\b(?:for|want|need|budget|so|but|looking|which|what|build|make|upgrade)\b|بدي|اريد|محتاج|ميزانيه|ميزانيتي|\d+\s*" + _MONEY
)


def find_owned(t: str) -> tuple[list[str], list[Model]]:
    """'I already have a case and a GTX 1650' -> ([case, gpu], [GTX 1650])"""
    owned: list[str] = []
    models: list[Model] = []
    for m in _OWNED.finditer(t):
        clause = _OWNED_END.split(m.group("rest"), maxsplit=1)[0]
        found = [x for x in find_models(clause) if x.kind in ("gpu", "cpu")]
        models += found
        owned += find_categories(clause) + [x.kind for x in found]
    return [c for c in dict.fromkeys(owned) if c in CATEGORY_SLUGS], list(dict.fromkeys(models))


def find_build_brands(t: str) -> tuple[str | None, str | None]:
    """(cpu brand, gpu brand) wanted in a whole PC. "AMD" makes both, so look at the words around it."""
    card = r"(?:gpus?|graphics?|video cards?|cards?|radeon|كرت|كروت)"
    gpu = "nvidia" if re.search(r"nvidia|geforce|\brtx\b|\bgtx\b|نفيديا", t) else None
    if re.search(rf"radeon|\brx ?\d|راديون|\bamd {card}|{card}(?: \S+){{0,3}} (?:from |by |to )?amd\b|(?:all|full|only)[- ]amd", t):
        gpu = "amd" if gpu is None else None
    rest = re.sub(r"(?:instead of|rather than|not|بدل) (?:an? )?(?:amd|intel|ryzen|nvidia|انتل)\b", " ", t)
    rest = re.sub(rf"\bamd {card}|{card}(?: \S+){{0,3}} (?:from |by |to )?amd\b", " ", rest)
    amd = bool(re.search(r"\bamd\b|ryzen|رايزن", rest))
    intel = bool(re.search(r"\bintel\b(?! ?arc)|انتل|\bcore (?:i\d|ultra)|\bi[3579]\b", rest))
    return (None if amd == intel else ("amd" if amd else "intel")), gpu


# --------------------------------------------------------------------------- spec filters ("27 inch 144hz", "2tb nvme")
def find_filters(t: str, category: str) -> dict:
    """Wishes about a product. A number means "at least", except where only the exact value makes sense."""
    f: dict = {}

    def number(pattern: str) -> int | None:
        m = re.search(pattern, t)
        return int(float(m.group(1))) if m else None

    wireless = bool(re.search(r"wireless|bluetooth|لاسلكي|بلوتوث|وايرلس", t))
    wired = bool(re.search(r"(?<!un)\bwired\b|\bcable|سلكي|بسلك", t)) and not wireless
    gb = number(r"(\d+)\s?(?:gb|g\b|جيجا|جيغا|قيقا)")
    tb = number(r"(\d+)\s?(?:tb|t\b|تيرا)")
    if category in ("mouse", "keyboard", "headset") and (wireless or wired):
        f["connection"] = "Wireless" if wireless else "Wired"
    if category == "monitor":
        if re.search(r"ultra ?-?wide|\b21:9\b|عريض", t):
            f["ultrawide"] = True
        if size := number(r"(\d{2})(?:\.\d)?\s?-?(?:\"|''|inch|in\b|بوصه|انش)"):
            f["size_in"] = size
        if hz := number(r"(\d{2,3})\s?(?:hz|هيرتز|هرتز)"):
            f["refresh_min"] = hz
        if res := find_resolution(t):
            f["resolution"] = {"4k": "4K", "1440p": "QHD", "1080p": "Full HD"}[res]
        if m := re.search(r"\b(oled|ips|va)\b", t):
            f["panel"] = m.group(1).upper()
        if re.search(r"\bcurved?\b|منحني", t):
            f["curved"] = True
    if category == "keyboard":
        if re.search(r"hall|magnetic|rapid trigger|مغناطيس", t):
            f["switch_type"] = "Magnetic (Hall effect)"
        elif re.search(r"mechanical|ميكانيك", t):
            f["switch_type"] = "Mechanical"
        if m := re.search(r"\b(60|65|75|96) ?%|\b(tkl|tenkeyless)\b|\b(full.?size)\b", t):
            f["layout"] = f"{m.group(1)}%" if m.group(1) else ("TKL" if m.group(2) else "Full size")
    if category == "mouse":
        if re.search(r"\bvertical|عمودي", t):
            f["shape"] = "Vertical"
        elif re.search(r"trackball", t):
            f["shape"] = "Trackball"
    if category == "headset" and re.search(r"noise.?cancel|\banc\b|عازل|عزل", t):
        f["noise_cancelling"] = True
    if category in ("mouse", "keyboard", "headset", "case") and (
            m := re.search(r"\b(white|pink|blue|red|green|purple)\b(?! ?switch)|(ابيض|بيضا)|(وردي|زهري)", t)):
        f["color"] = m.group(1).capitalize() if m.group(1) else ("White" if m.group(2) else "Pink")
    if category == "ram":
        if gb:
            f["capacity_gb"] = gb
        if m := re.search(r"ddr([45])", t):
            f["memory_type"] = f"DDR{m.group(1)}"
    if category == "storage":
        if tb or gb:
            f["capacity_min"] = tb * 1000 if tb else gb
        if re.search(r"nvme|m\.?2\b", t):
            f["storage_type"] = "NVMe SSD"
        elif re.search(r"\bsata\b", t):
            f["storage_type"] = "SATA SSD"
        elif re.search(r"\bhdd|hard ?d", t):
            f["storage_type"] = "HDD"
        elif re.search(r"\bssd|اس اس دي", t):
            f["storage_type"] = "SSD"  # any kind of SSD
    if category == "psu":
        if watts := number(r"(\d{3,4})\s?(?:w\b|watts?|واط)"):
            f["wattage_min"] = watts
        if m := re.search(r"\b(bronze|gold|platinum)\b", t):
            f["efficiency"] = f"80+ {m.group(1).capitalize()}"
    if category == "gpu":
        if brand := find_gpu_brand(t):
            f["chip_maker"] = brand
        if gb:
            f["vram_min"] = gb
    if category in ("cpu", "motherboard", "cooler"):
        if category != "cooler" and (m := re.search(r"\b(am[45])\b|\blga ?(1700|1851|1200|1151)\b", t)):
            f["socket"] = m.group(1).upper() if m.group(1) else f"LGA{m.group(2)}"
        if category == "cpu" and (brand := find_cpu_brand(t)):
            f["cpu_brand"] = brand
        if category == "motherboard":
            if m := re.search(r"ddr([45])", t):
                f["memory_type"] = f"DDR{m.group(1)}"
            if re.search(r"wi-?fi|واي ?فاي", t):
                f["wifi"] = True
        if category == "cooler":
            if re.search(r"liquid|water|\baio\b|ماي", t):
                f["cooler_type"] = "Liquid"
            elif re.search(r"\bair\b|هواي", t):
                f["cooler_type"] = "Air"
            if size := number(r"\b(120|240|280|360|420)\b"):
                f["radiator_mm"] = size
    if brand := find_brand(t, category):
        f["brand"] = brand
    return f


_SPECIFIC_BRANDS = {
    "ASUS": r"\basus\b|اسوس", "MSI": r"\bmsi\b", "Gigabyte": r"gigabyte|جيجابايت", "Corsair": r"corsair|كورسير",
    "Kingston": r"kingston", "Samsung": r"samsung|سامسونج", "NZXT": r"nzxt", "Lian Li": r"lian ?li",
    "Cooler Master": r"cooler ?master", "DeepCool": r"deep ?cool", "G.Skill": r"g\.? ?skill", "Crucial": r"crucial",
    "Seasonic": r"seasonic", "Zotac": r"zotac", "Sapphire": r"sapphire", "ASRock": r"asrock", "Thermaltake": r"thermaltake",
    "Logitech": r"logitech|لوجيتك|لوجيتيك", "Razer": r"razer|ريزر", "Redragon": r"redragon", "Fantech": r"fantech",
}


def find_brand(t: str, category: str) -> str | None:
    for name, pattern in _SPECIFIC_BRANDS.items():
        if re.search(pattern, t):
            return name
    return detect_accessory_brand(t) if category in ACCESSORY_SLUGS else None


def find_cpu_brand(t: str) -> str | None:
    amd = bool(re.search(r"\bryzen\b|\bamd\b(?! ?(?:gpu|graphics|card|radeon))|رايزن|معالج amd", t))
    intel = bool(re.search(r"\bintel\b(?! ?arc)|\bcore (?:i\d|ultra)|انتل", t))
    return None if amd == intel else ("amd" if amd else "intel")


def find_gpu_brand(t: str) -> str | None:
    nvidia = bool(re.search(r"nvidia|geforce|\brtx\b|\bgtx\b|نفيديا|انفيديا", t))
    amd = bool(re.search(r"radeon|\brx\b|\bamd\b|راديون", t))
    arc = bool(re.search(r"\barc\b", t))
    if nvidia + amd + arc != 1:
        return None
    return "nvidia" if nvidia else ("amd" if amd else "intel")


# --------------------------------------------------------------------------- the whole message
_PC = re.compile(r"\b(?:build(?:s|ing)?|pcs?|computers?|desktops?|rigs?|setup|set up)\b|تجميع|تجميعه|جهاز|اجهزه|كمبيوتر|كومبيوتر|حاسوب|حاسب|بي ?سي|سيت ?اب")
# "a monitor for my gaming pc", "pc case": the PC is not what they want to buy
_FOR_PC = re.compile(
    r"\b(?:for|in|to|on|inside|with)\s+(?:a|an|my|the|this|our)?\s*(?:\w+\s){0,2}?(?:pc|computer|build|desktop|rig|setup)\b|"
    r"\bpc (?=case|part|monitor|speaker|screen|mouse|keyboard|headset|fan)|لل?(?:جهاز|كمبيوتر)|لجهازي|لكمبيوتري"
)
_FULL_SETUP = re.compile(r"(?:full|complete|whole|entire) (?:\w+ )?(?:setup|set)\b|with (?:all )?(?:the )?(?:accessories|peripherals|everything)|"
                         r"سيت ?اب كامل|مع (?:كل )?(?:ال)?(?:ملحقات|اكسسوارات)|كامل مع")


@dataclass
class Message:
    text: str
    arabic: bool
    categories: list[str]
    owned: list[str]
    owned_models: list[Model]
    models: list[Model]
    money: Money
    use_case: str | None
    resolution: str | None
    wants_pc: bool
    full_setup: bool
    words: int = 0
    extras: list[str] = field(default_factory=list)  # accessories to buy together with the PC

    def has(self, pattern: str) -> bool:
        return bool(re.search(pattern, self.text))

    @property
    def parts(self) -> list[str]:
        """Categories they ask about (not the ones they already have)."""
        return [c for c in self.categories if c not in self.owned]

    @property
    def specific(self) -> bool:
        """Mentions something concrete, so it is more than small talk."""
        return bool(self.categories or self.models or self.money or self.use_case or self.wants_pc)


def read_message(raw: str) -> Message:
    t = normalise(raw)
    # Without the model names: "best gpu for a ryzen 5 7600" asks about graphics cards, not processors,
    # and a GTX 1080 is not a 1080p screen.
    plain = _scan_models(t)[1]
    categories = find_categories(plain)
    owned, owned_models = find_owned(t)
    without_target = t
    for m in _FOR_PC.finditer(t):
        # Only when a product comes first: "mouse for my pc" is a mouse, "money for a pc" is a PC.
        if m.group().startswith("pc ") or find_categories(t[: m.start()]) or find_models(t[: m.start()]):
            without_target = without_target.replace(m.group(), " ", 1)
    wants_pc = bool(_PC.search(without_target))
    full = bool(_FULL_SETUP.search(t))
    money, resolution = find_money(t), find_resolution(plain)
    if money.high in (2000, 4000) and not re.search(r"1440|2160|hd\b", t):
        resolution = None  # "budget is 2k" is money, not a screen
    message = Message(
        text=t, arabic=is_arabic(raw), categories=categories, owned=owned, owned_models=owned_models, models=find_models(t), money=money,
        use_case=find_use_case(t), resolution=resolution, wants_pc=wants_pc or full, full_setup=full,
        words=len(t.split()),
    )
    if message.wants_pc:
        asked = list(ACCESSORY_SLUGS) if full else [c for c in categories if c in ACCESSORY_SLUGS]
        message.extras = [c for c in asked if c not in owned]
    return message
