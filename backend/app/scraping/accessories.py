"""Understand accessory titles: monitors, mice, keyboards and headsets.

normalize.parse_part() handles the PC parts and calls parse_accessory() for these four.
Titles look like

    iGeek       "LG 27U411A-B 27" U4 FHD IPS Monitor – 120Hz"
    CompuJordan "LG 27" 27U411A-B UltraGear™ FHD 120Hz IPS Monitor"
    Oriental    "Logitech G Pro X Superlight 2 Wireless Gaming Mouse 60g USB-C - White"

How the same product is recognised in two stores:
* monitors have a factory model code (27U411A) - brand + code is the identity;
* mice / keyboards / headsets do not, so the model words left after removing the marketing
  words must be the same, plus these variants must be equal: wired/wireless, colour,
  key-switch colour, keyboard size.
As everywhere in this project: missing a match is better than merging two different products.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Checked before the PC-part brand list. (HyperX headsets are not Kingston products any more.)
_BRANDS: list[tuple[str, str]] = [
    ("HyperX", r"hyper\s?x"), ("Logitech", r"logitech|logi"), ("SteelSeries", r"steel\s?series|arctis|aerox"),
    ("Razer", r"razer"), ("LG", r"lg"), ("Samsung", r"samsung"), ("Dell", r"dell|alienware"),
    ("HP", r"hp|omen"), ("AOC", r"aoc|agon"), ("BenQ", r"benq|zowie"), ("ViewSonic", r"view\s?sonic"),
    ("Acer", r"acer|predator"), ("Lenovo", r"lenovo|thinkvision"), ("Philips", r"philips|evnia"),
    ("Huawei", r"huawei"), ("Xiaomi", r"xiaomi|redmi"), ("KOORUI", r"koorui"), ("Titan Army", r"titan\s?army"),
    ("Hisense", r"hisense"), ("Apple", r"apple"), ("Microsoft", r"microsoft"), ("Sony", r"sony"), ("JBL", r"jbl"),
    ("Corsair", r"corsair"), ("Glorious", r"glorious"), ("Attack Shark", r"attack\s?shark"),
    ("Ajazz", r"ajazz"), ("Aula", r"aula"), ("Keychron", r"keychron"), ("Marvo", r"marvo"),
    ("Meetion", r"meetion"), ("Sades", r"sades"), ("Kotion Each", r"kotion(?:\s?each)?"),
    ("Onikuma", r"onikuma"), ("Machenike", r"machenike"), ("GravaStar", r"gravastar"),
    ("Royal Kludge", r"royal\s?kludge|rk"), ("Ducky", r"ducky"), ("Finalmouse", r"final\s?mouse"),
    ("Pulsar", r"pulsar"), ("Lamzu", r"lamzu"), ("Endgame Gear", r"endgame\s?gear"), ("VGN", r"vgn|vxe"),
    ("Xtrike Me", r"xtrike(?:\s?me)?"), ("Ugreen", r"ugreen"), ("HAING", r"haing"), ("Dobe", r"dobe"),
    ("JEQANG", r"jeqang"), ("Rapoo", r"rapoo"), ("A4Tech", r"a4\s?tech|bloody"), ("Trust", r"trust"),
    ("Abkoncore", r"abko(?:ncore)?"), ("Porodo", r"porodo"), ("Anker", r"anker|soundcore"),
    ("Edifier", r"edifier"), ("EPOS", r"epos|sennheiser"), ("Turtle Beach", r"turtle\s?beach|roccat"),
    ("Jabra", r"jabra"), ("Skullcandy", r"skull\s?candy"), ("Creative", r"creative"), ("Poly", r"poly|plantronics"),
    ("Beyerdynamic", r"beyerdynamic"), ("Delux", r"delux"), ("Ziyoulang", r"ziyoulang"), ("Remax", r"remax"),
    ("Bose", r"bose"), ("AWEI", r"awei"), ("Audio-Technica", r"audio[\s-]?technica"), ("Fifine", r"fifine"),
    ("Cooler Master", r"cooler\s?master"), ("Genius", r"genius"), ("Wooting", r"wooting"), ("Targus", r"targus"),
]
_BRAND_RES = [(name, re.compile(rf"(?<![a-z0-9])(?:{pat})(?![a-z0-9])", re.I)) for name, pat in _BRANDS]


def detect_accessory_brand(text: str) -> str | None:
    """The earliest accessory brand in the text (the brand comes first in almost every title)."""
    found = [(m.start(), name) for name, regex in _BRAND_RES if (m := regex.search(text))]
    return min(found)[1] if found else None


UNIDENTIFIED = "?"  # nothing in the title says which model it is, so it never matches another product


@dataclass
class Accessory:
    """What parse_accessory() found; normalize.parse_part() turns it into a ParsedPart."""

    identity: str  # the category-specific part of the match key
    model_text: str  # text whose words/codes must match across stores ("" = identity is enough)
    specs: dict = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)


# --------------------------------------------------------------------------- not the product itself
# Never the product, wherever the words appear.
_NEVER = {
    "monitor": r"north bayou|monitor (?:arm|stand|mount|bracket|brackret|riser)|dual arm|(?:desk|wall) mount|gas[\s-]?spring|"
               r"light\s?bar|projector|drawing tablet|pen display|\btablet\b|baby monitor|television|smart tv|trofeo vision",
    "mouse": r"mouse\s?pad|mousepad|desk\s?mat|mouse bungee|mouse combo|keyboard",
    "keyboard": r"keycaps? set|\bfolio\b|combo touch|switch(?:es)? (?:set|pack)|keyboard (?:case|cover)|numpad|\blube\b|puller",
    "headset": r"ear\s?buds?\b|\btws\b|true wireless|in-ear|airpods|sound cards?\b|headset (?:stand|holder|hanger)|ear hooks|neckband|soundbar|interface|"
               r"\bvr\b|virtual reality",
}
# Fine after the product word ("Gaming Keyboard with wrist rest"), but on their own they mean
# that the item is an add-on ("Wooden wrist rest 60%").
_ADD_ON = {
    "monitor": r"\b(?:arm|mount|bracket|holder|cable|adapter|stand|cleaner|protector)\b",
    "mouse": r"\b(?:skates|grip tape|glides|dock|cable|receiver)\b",
    "keyboard": r"\b(?:wrist rest|palm rest|key\s?caps?|keypad|mouse\s?pad|desk\s?mat|cable)\b",
    "headset": r"\b(?:stand|holder|hanger|earphones?|speakers?|ear\s?pads?|cushions?|cable|splitter|adapter|microphone)\b",
}
_NOUN = {
    "monitor": r"\b(?:monitor|display|\d{2,3}hz)\b", "mouse": r"\b(?:mouse|trackball)\b", "keyboard": r"\bkeyboard\b",
    "headset": r"\b(?:headsets?|headphones?)\b",
}


def is_add_on(title: str, category: str) -> bool:
    """Mouse pads, monitor arms, earbuds... are listed in the same store category as the real thing."""
    if re.search(_NEVER[category], title, re.I):
        return True
    extra = re.search(_ADD_ON[category], title, re.I)
    noun = re.search(_NOUN[category], title, re.I)
    if noun is None and any(re.search(_NOUN[other], title, re.I) for other in _NOUN if other != category):
        return True  # a headset that the store filed under keyboards
    return bool(extra and (noun is None or extra.start() < noun.start()))


_WIRELESS = re.compile(
    r"wireless|bluetooth|\bbt\b|2\.4\s?g|tri[\s-]?mode|dual[\s-]?mode|light\s?speed|hyper\s?speed|multi[\s-]?device|"
    r"slipstream|\d{2,3}bt\b", re.I
)
_COLORS = [
    # "black" (and Logitech's graphite) is the default edition, so it is shown but never separates two offers.
    ("White", r"white|off-white|snow|moonlight"), ("Pink", r"pink|rose|sakura|quartz|magenta"),
    ("Blue", r"blue|navy|cyan|aqua"), ("Red", r"red|crimson"), ("Green", r"green|mint"),
    ("Purple", r"purple|lavender|lilac|violet"), ("Yellow", r"yellow"), ("Orange", r"orange"),
    ("Grey", r"gr[ae]y|silver|titanium"), ("Beige", r"beige|cream|sand|ivory"),
    ("Black", r"black|graphite|charcoal"),
]
_COLOR_RES = [(name, re.compile(rf"\b(?:{pat})\b", re.I)) for name, pat in _COLORS]
_SWITCH = re.compile(
    r"\b(red|blue|brown|yellow|black|silver|green|purple|pink|white|orange|linear|tactile|clicky)\s*(?:mechanical\s*)?"
    r"(?:\w+\s)?switch(?:es)?\b|\((red|blue|brown|yellow|linear|tactile|clicky)\)|"
    r"\bcherry\s?mx\s?(?:rgb\s?)?(red|blue|brown|black|silver)\b", re.I
)


def _color(text: str, specs: dict, flags: set[str]) -> None:
    """Colour edition. A two-tone product ("White/Pink") keeps both names."""
    found = sorted((m.start(), name) for name, regex in _COLOR_RES if (m := regex.search(text)))
    names = list(dict.fromkeys(name for _, name in found))[:2]
    if not names:
        return
    specs["color"] = "/".join(names)
    special = [n.lower() for n in names if n != "Black"]
    if special:
        flags.add("color:" + "+".join(sorted(special)))


# --------------------------------------------------------------------------- monitors
_SIZE = re.compile(r"(?<![\d.])(\d{2}(?:\.\d{1,2})?)\s*(?:\"|''|″|”|“|-?\s?inch(?:es)?\b|-inch\b|in\b)", re.I)
_RESOLUTIONS = [  # first match wins, so the longer names come first
    ("6K", r"\b6k\b|6144"), ("5K", r"\b5k(?:2k)?\b|5120\s?x\s?2160"),
    ("5120x1440", r"\bdqhd\b|5120\s?x\s?1440|dual qhd"),
    ("4K", r"\b4k\b|\buhd\b|3840\s?x\s?2160|2160p"),
    ("3440x1440", r"\bu\s?w\s?-?qhd\b|3440\s?x\s?1440|\bwqhd\+|ultra\s?wide[^|]{0,12}qhd"),
    ("QHD", r"\bw?qhd\b|\bqhd\b|\b2k\b|2560\s?x\s?1440|1440p"),
    ("2560x1080", r"\bw\s?u?w?fhd\b(?=.*ultra\s?wide)|2560\s?x\s?1080|\bwfhd\b|\buwfhd\b|ultra\s?wide[^|]{0,12}fhd"),
    ("Full HD", r"\bf\s?hd\b|full[\s-]?hd|1920\s?x\s?1080|1080p|\bwuxga\b"),
    ("HD", r"\bhd\+?\b|1366\s?x\s?768|1600\s?x\s?900"),
]
_RESOLUTION_RES = [(name, re.compile(pat, re.I)) for name, pat in _RESOLUTIONS]
_NOT_A_CODE = re.compile(
    r"^(?:\d+(?:\.\d+)?(?:hz|ms|k|p|w|r|bit|mm|cm|inch|in|nits?|ppi|in1|g|gb|m|y|d|x\d+\w*)|\d+x\d+\w*|hdr\d*\+?|"
    r"dci-?p\d*|p3|10bit|8bit|srgb\d*|dp\d*|hdmi\d*|usb.*|type-c|[ux]\d|g\d\d?|rj45|vesa\d*|"
    r"\d+(?:st|nd|rd|th)|qd-oled|wqhd.*|\d+hz.*|ips\d*|4k.*|5k.*|1ms.*|0-\d+ms|[12]k|cd\d*|v\d)$", re.I
)
# MSI / HP / Samsung add a generation behind the code: "PRO MP273 E14", "272QP X24", "P24v G5".
_GENERATION = re.compile(r"^(?:[ex]\d{1,3}[a-z]?|g\d{1,2}|gen\d)$", re.I)


def monitor_code(title: str, brand: str | None) -> str | None:
    """'MSI MAG 274QRFW X32 27" WQHD' -> '274qrfw-x32';  'LG 27" 27GS75Q-B ...' -> '27gs75q'"""
    words = [w.strip(".,;:()[]'\"*") for w in re.split(r"[\s/|,]+", title)]
    for i, word in enumerate(words):
        w = word.lower()
        if len(w) < 4 or not re.search(r"\d", w) or not re.search(r"[a-z]", w) or _NOT_A_CODE.match(w):
            continue
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", w) or w == (brand or "").lower():
            continue
        code = re.sub(r"-[bw]$", "", w)  # "-B" / "-W" = black / white edition
        if brand in ("MSI", "HP"):  # "272QP QD-OLED X24" and "272QP QD-OLED X50" are different monitors
            for nxt in words[i + 1:i + 3]:
                if _GENERATION.match(nxt):
                    return f"{code}-{nxt.lower()}"
        return code
    return None


def _parse_monitor(title: str, brand: str | None) -> Accessory | None:
    low = title.lower()
    specs: dict = {}
    flags: set[str] = set()
    if m := _SIZE.search(title):
        size = float(m.group(1))
        if 14 <= size <= 60:
            specs["size_in"] = int(size + 0.5)  # 23.8" and 24" are the same class
    if "size_in" not in specs and (m := re.search(r"(?<![\w.-])(\d{2})[a-z]{1,2}\d", low)):  # LG 27MP59G
        if 19 <= int(m.group(1)) <= 57:
            specs["size_in"] = int(m.group(1))
    for name, regex in _RESOLUTION_RES:
        if regex.search(title):
            specs["resolution"] = name
            break
    rates = [int(r) for r in re.findall(r"(?<!\d)(\d{2,3})\s?hz\b", low) if 50 <= int(r) <= 750]
    if rates:
        specs["refresh_hz"] = max(rates)
    if re.search(r"oled", low):
        specs["panel"] = "OLED"
    elif re.search(r"\bips\b", low):
        specs["panel"] = "IPS"
    elif re.search(r"\bva\b", low):
        specs["panel"] = "VA"
    elif re.search(r"\btn\b", low):
        specs["panel"] = "TN"
    if re.search(r"curved?\b|\b\d{3,4}r\b", low):
        specs["curved"] = True
    if m := re.search(r"(?<![\d.])(0\.\d+|\d)\s?ms\b", low):
        specs["response_ms"] = float(m.group(1)) if "." in m.group(1) else int(m.group(1))
    _color(title, specs, flags)

    code = monitor_code(title, brand)
    # The code drops "-B" / "-W" because some stores leave it out. Two titles that both state it must agree.
    if code and (m := re.search(rf"(?<![a-z0-9]){re.escape(code.split('-x')[0])}-([bw])(?![a-z0-9])", low)):
        specs["_suffix"] = m.group(1)
    if code and brand == "Samsung":  # one Samsung code covers every size: Odyssey G3 (AG320) 24" / 27" / 32"
        code = f"{code}|{specs.get('size_in', '?')}"
    if code:
        # The code already says everything (size, panel, refresh rate), so nothing else has to match.
        return Accessory(code, "", specs, {f for f in flags if f == "color:white"} if brand != "LG" else set())
    if "size_in" not in specs:
        return None  # not enough information to call it a monitor
    # No model code, e.g. 'HP 27" Full HD Curved Monitor': comparable by specs, never merged by name.
    return Accessory(f"{specs['size_in']}|{specs.get('resolution', '?').lower()}|{specs.get('refresh_hz', '?')}",
                     UNIDENTIFIED, specs, flags)


# --------------------------------------------------------------------------- mice
def _parse_mouse(title: str) -> Accessory | None:
    low = title.lower()
    specs: dict = {"connection": "Wireless" if _WIRELESS.search(title) else "Wired"}
    flags = {specs["connection"].lower()}
    dpis = [int(d.replace(",", "").replace(".", "")) for d in re.findall(r"(\d{1,2}[,.]?\d{3})\s?-?dpi", low)]
    dpis += [int(float(d) * 1000) for d in re.findall(r"(\d{1,2}(?:\.\d)?)k\s?dpi", low)]
    if dpis and 800 <= max(dpis) <= 60000:
        specs["dpi"] = max(dpis)
    if m := re.search(r"(?<!\d)(\d{2,3})\s?g(?:ram)?s?\b", low):
        if 25 <= int(m.group(1)) <= 180:
            specs["weight_g"] = int(m.group(1))
    specs["gaming"] = bool(re.search(r"gam(?:ing|er)|esport", low))
    if m := re.search(r"\b(glossy|matte)\b", low):
        specs["finish"] = m.group(1).title()
    if re.search(r"vertical", low):
        specs["shape"] = "Vertical"
    elif re.search(r"trackball", low):
        specs["shape"] = "Trackball"
    elif re.search(r"\bergo(?:nomic)?\b", low):
        specs["shape"] = "Ergonomic"
    _color(title, specs, flags)
    return Accessory("mouse", title, specs, flags)


# --------------------------------------------------------------------------- keyboards
_KEYBOARD_SIZES = [
    ("60%", r"60\s?%|\b6[0-4][\s-]?keys?\b"), ("65%", r"65\s?%|\b6[5-8][\s-]?keys?\b"),
    ("75%", r"75\s?%|\b(?:7[5-9]|8[0-4])[\s-]?keys?\b"), ("TKL", r"\btkl\b|80\s?%|tenkeyless|\b8[5-9][\s-]?keys?\b"),
    ("96%", r"9[5-8]\s?%|\b9[4-9][\s-]?keys?\b|\b100[\s-]?keys?\b"), ("Full size", r"full[\s-]?size|\b10[4-9][\s-]?keys?\b|100\s?%"),
    ("60%", r"\bmini\b"),
]
_KEYBOARD_SIZE_RES = [(name, re.compile(pat, re.I)) for name, pat in _KEYBOARD_SIZES]


def _parse_keyboard(title: str) -> Accessory | None:
    low = title.lower()
    specs: dict = {"connection": "Wireless" if _WIRELESS.search(title) else "Wired"}
    flags = {specs["connection"].lower()}
    for name, regex in _KEYBOARD_SIZE_RES:
        if regex.search(title):
            specs["layout"] = name
            break
    if re.search(r"hall[\s-]?effect|magnetic|analog|\bhe\b|rapid[\s-]?trigger", low):
        specs["switch_type"] = "Magnetic (Hall effect)"
    elif re.search(r"mechanical|switch(?:es)?\b|cherry\s?mx|gateron|hot[\s-]?swap", low):
        specs["switch_type"] = "Mechanical"
    elif re.search(r"optical", low):
        specs["switch_type"] = "Optical"
    elif re.search(r"membrane|scissor|slim|silent|office|multi[\s-]?device", low):
        specs["switch_type"] = "Membrane"
    if "layout" in specs and not re.search(r"\b[a-z]{1,4}\d{2,}", low):
        # "GMMK Full Size" / "GMMK 60%": without a model number the size tells the versions apart.
        flags.add(f"layout:{specs['layout'].lower()}")
    if re.search(r"\bapple\b.*(?:numeric|number)", low):
        flags.add("numpad")
    rest = title
    if m := _SWITCH.search(title):
        switch = next(g for g in m.groups() if g).capitalize()
        specs["switch"] = switch
        flags.add(f"switch:{switch.lower()}")
        rest = title.replace(m.group(0), " ")  # "Red Switch" is not a red keyboard
    specs["gaming"] = bool(re.search(r"gam(?:ing|er)|esport", low))
    if re.search(r"combo|bundle|(?:\+|&|and|with)\s*(?:\w+\s){0,2}mouse|mouse\s*(?:\+|&|and)", low):
        specs["with_mouse"] = True
        flags.add("combo")
    _color(rest, specs, flags)
    return Accessory("keyboard", rest, specs, flags)


# --------------------------------------------------------------------------- headsets
def _parse_headset(title: str) -> Accessory | None:
    low = title.lower()
    specs: dict = {"connection": "Wireless" if _WIRELESS.search(title) else "Wired"}
    flags = {specs["connection"].lower()}
    if re.search(r"active noise|\banc\b|noise[\s-]?cancell?ing (?:over|wireless|headphones|bluetooth)|adaptive noise|\d{3}nc\b", low):
        specs["noise_cancelling"] = True
    if re.search(r"7\.1|surround|spatial", low):
        specs["surround"] = True
    specs["gaming"] = bool(re.search(r"gam(?:ing|er)|esport", low))
    if "chroma" in low:  # Razer sells "Barracuda X" and "Barracuda X Chroma"
        flags.add("chroma")
    _color(title, specs, flags)
    return Accessory("headset", title, specs, flags)


# Marketing words that say nothing about WHICH mouse / keyboard / headset it is.
MARKETING_WORDS = set(
    """wireless wired gaming gamer game mouse mice keyboard keyboards headset headsets headphone headphones mic
    microphone monitor display rgb argb led backlit backlight backlighting lighting lightsync chroma aura bluetooth bt usb type
    receiver dongle mode tri dual triple multi device devices lightspeed hyperspeed lightforce hybrid hero sensor
    optical laser mechanical magnetic membrane analog hall effect he switch switches switchable swappable hot
    swap keys key keycaps layout us uk ar arabic english en international version black white pink blue red green
    purple grey gray silver rose graphite charcoal color colour ergonomic lightweight ultralight ultra-lightweight
    light weight ambidextrous programmable buttons button matte glossy spare polling rate adjustable rechargeable battery life hours
    long lasting charging fast scrolling performance comfortable comfort natural typing over ear on overear stereo surround
    sound virtual spatial noise cancelling canceling cancellation isolating active adaptive anc drivers driver
    mm jack aux foldable detachable built in for pc mac ps4 ps5 xbox playstation nintendo console windows laptop
    computer office with and the of a an new edition w connection connectivity mouse full size portable compact slim esport
    esports professional pro-grade grade high quality low latency profile design per anti ghosting dustproof
    waterproof resistant honeycomb shell side grips rubber feedback smart quiet silent click clicks easy up to
    dpi ips hz inch curved flat screen lcd height tilt stand flicker free freesync premium sync compatible anti-glare
    glare blue-light warranty years year""".split()
)

# Numbers that describe the product instead of naming it: 26000 dpi, 8000hz, 50mm, 16.8m colours...
_SPEC_NUMBER = re.compile(
    r"^(?:\d+(?:hz|khz|k|kf|g|gb|mm|ms|h|hr|hrs|m|in|in1|inch|dpi|ghz|x\d+\w*|st|nd|rd|th|million|bit)|"
    r"\d{5,}|[1248]000|usb\d?|bt\d*|ps\d|ipx?\d|20[12]\d)$"
)
_ROMAN = {"ii": "2", "iii": "3", "iv": "4"}
_MODEL_END = re.compile(r"\s[-|:]\s|[,(|]|:\s|\sw/|\swith\s|\sfor\s|\s-\w|\w-\s", re.I)


def _model_tokens(text: str, brand: str | None) -> tuple[set[str], set[str]]:
    text = re.sub(r"\bpro level\b|\bpro audio\b|\d+(?:\.\d+)?\s?%|(?<!\d)\d{1,3},\d{3}\b|\b\d+\.\d+\w*", " ", text.lower())
    text = re.sub(r"\b\d+\s?(?:keys?|buttons?|drivers?|grams?|hours?|dpi|hz|mm|ms)\b|/\s?\w{1,3}(?=[\s/]|$)", " ", text)
    text = re.sub(r"\bgen(?:eration)?\s?(\d)\b", r"gen\1", text)
    skip = set(re.split(r"[^a-z0-9]+", (brand or "").lower())) | MARKETING_WORDS
    if brand == "ASUS":
        skip |= {"rog"}
    words, codes = set(), set()
    for tok in re.split(r"[^a-z0-9+]+", text):
        tok = _ROMAN.get(tok, tok)
        if not tok or tok in skip or _SPEC_NUMBER.match(tok):
            continue
        (codes if any(ch.isdigit() for ch in tok) else words).add(tok)
    return words, codes


def model_tokens(text: str, brand: str | None) -> tuple[set[str], set[str]]:
    """(model words, model codes) of a mouse / keyboard / headset.

    The model comes before the first comma, dash or bracket; the marketing text behind it is
    only used when nothing in front of it names a model.
    """
    if text == UNIDENTIFIED:
        return {UNIDENTIFIED}, set()
    ends = [m.start() for m in _MODEL_END.finditer(text)] + [len(text)]
    for end in ends:
        words, codes = _model_tokens(text[:end], brand)
        if codes or words:
            break
    # "USB Flexible Keyboard" has no model words at all
    return (words, codes) if words or codes else ({UNIDENTIFIED}, set())


_PARSERS = {"mouse": _parse_mouse, "keyboard": _parse_keyboard, "headset": _parse_headset}


def parse_accessory(title: str, category: str, brand: str | None) -> Accessory | None:
    """Returns None for things that are sold next to the product (mouse pads, monitor arms, earbuds...)."""
    if is_add_on(title, category):
        return None
    if category == "monitor":
        return _parse_monitor(title, brand)
    found = _PARSERS[category](title)
    if re.search(r"\bfor mac\b", title, re.I):
        found.flags.add("mac")
    if re.search(r"\b4k/8k\b", title, re.I):  # Glorious sells a 1K and a 4K/8K version of one mouse
        found.flags.add("polling:8k")
    if sensor := re.search(r"\bpaw\s?(\d{4})", title, re.I):
        found.flags.add(f"sensor:{sensor.group(1)}")
        found.specs["sensor"] = f"PAW{sensor.group(1)}"
    return found
