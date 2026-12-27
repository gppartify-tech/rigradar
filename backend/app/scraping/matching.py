"""Cross-store product matching (a small "entity resolution" problem).

Given a freshly parsed listing, find the canonical Product it belongs to, or create one.

Two listings are the same product when ALL of these hold:
1. same category and same match key   (e.g. "gpu|asus|rtx 5070 ti|16")
2. same variant flags                 (WiFi / white / "MAX" / DDR4 ...)
3. same model codes                   (e.g. {"b650m"} or {"rm850e"})
4. same one- and two-letter suffixes  (B760M-K / -R, GX / GM, "OC")
5. same variant words                 ("Pro", "Mini", "Evo" ...)
6. no conflict between specs both titles state (CL36 is not CL40, Gold is not Bronze)
7. similar model words                (one name may say more, but not something else)
8. the store does not already list it under another title (processors excepted: tray and box)

We deliberately prefer *missing* a match over a wrong one: two separate product
pages are a small annoyance, but comparing the prices of two different cards
would mislead users.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Offer, Product
from app.scraping.accessories import UNIDENTIFIED
from app.scraping.normalize import ParsedPart

# Minimum fuzzy similarity of the model words, per category.
THRESHOLDS = {
    "cpu": 0,  # the CPU model number alone identifies the part
    "gpu": 85,
    "motherboard": 90,
    "ram": 85,
    "storage": 85,
    "psu": 85,
    "case": 87,
    "cooler": 87,
    # Accessory names differ by one short word ("Superlight 2" / "Superlight 2 SE"), so the model
    # words have to be identical; monitors are identified by their model code alone.
    "monitor": 100,
    "mouse": 100,
    "keyboard": 100,
    "headset": 100,
}
# Words too generic to identify a product line on their own: "OC" must not match "WINDFORCE OC".
GENERIC_WORDS = {"oc", "gaming", "rgb", "argb", "edition", "pro", "plus", "v2", "x", "a", "e"}
# Short words that are ordinary English or title noise, not part of a model name.
SHORT_FILLER = {"an", "as", "at", "by", "in", "is", "it", "no", "of", "on", "or", "to", "up", "tg", "s"}
# Words that always name a different model, even when the other title is otherwise the same.
VARIANT_WORDS = {
    "pro", "plus", "max", "mini", "lite", "elite", "ultra", "evo", "vision", "digital", "refined", "dark",
    "royal", "neo", "wood", "horizon", "compact", "touch",
    "gundam", "evangelion", "cyberpunk",  # special editions
}
# Specs that tell two parts apart when both titles state them.
CONFLICTING_SPECS = ("cas_latency", "efficiency", "modular", "atx_version", "vram_type", "finish", "drive_format", "_suffix", "_fans")


def suffixes(words: set[str]) -> set[str]:
    """The one- and two-letter words of a model name: a single different letter is another product."""
    return {w for w in words if len(w) <= 2} - SHORT_FILLER


def words_match(a: str, b: str, threshold: int) -> tuple[bool, float]:
    set_a, set_b = set(a.split()), set(b.split())
    if threshold >= 100:
        same = set_a == set_b and UNIDENTIFIED not in set_a
        return same, 100.0 if same else 0.0
    if suffixes(set_a) != suffixes(set_b) or (set_a ^ set_b) & VARIANT_WORDS:
        return False, 0.0
    # "evo" on one side and "vision" on the other: two names, however much else they share.
    # A spelling slip ("phanton" / "phantom") is still allowed.
    only_a, only_b = set_a - set_b, set_b - set_a
    if only_a and only_b and not all(any(fuzz.ratio(x, y) >= 80 for y in only_b) for x in only_a):
        return False, 0.0
    if not set_a and not set_b:
        return True, 100.0
    if not set_a or not set_b:
        return False, 0.0
    score = fuzz.token_set_ratio(a, b)
    if set_a != set_b and (set_a < set_b or set_b < set_a):
        smaller = set_a if set_a < set_b else set_b
        if not smaller - GENERIC_WORDS:
            return False, score
    return score >= threshold, score


def is_same_part(parsed: ParsedPart, product: Product) -> tuple[bool, float]:
    if product.category != parsed.category or product.match_key != parsed.key:
        return False, 0.0
    if parsed.category == "cpu":
        return True, 100.0
    specs = product.specs or {}
    if set(specs.get("_flags", [])) != set(parsed.flags):
        return False, 0.0
    if set(specs.get("_codes", [])) != set(parsed.codes):
        return False, 0.0
    if any(specs.get(k) and parsed.specs.get(k) and specs[k] != parsed.specs[k] for k in CONFLICTING_SPECS):
        return False, 0.0
    return words_match(parsed.words, specs.get("_words", ""), THRESHOLDS.get(parsed.category, 87))


def listing_name(title: str) -> str:
    """A title without spelling noise, to tell a repeated listing from a second product."""
    return re.sub(r"[^a-z0-9]", "", title.lower().replace("(copy)", ""))


def sold_separately(category: str, title: str, listed: Iterable[str]) -> bool:
    """A store that lists two different titles sells two different things (colour, finish, model).

    `listed` are the titles that store already has on a product. Processors are the exception:
    "Tray" and "Box" are the same chip.
    """
    return category != "cpu" and any(listing_name(other) != listing_name(title) for other in listed)


def best_match(parsed: ParsedPart, candidates: list[Product]) -> Product | None:
    best, best_score = None, (-1.0, -1.0)
    for product in candidates:
        same, score = is_same_part(parsed, product)
        if not same:
            continue
        # Several products can fit: take the one whose name is closest.
        rank = (score, fuzz.token_sort_ratio(parsed.name.lower(), product.name.lower()))
        if rank > best_score:
            best, best_score = product, rank
    return best


def add_details(product: Product, parsed: ParsedPart, image_url: str | None) -> None:
    """Fill in what the product does not know yet (e.g. VRAM from a better title)."""
    merged = dict(product.specs or {})
    changed = False
    for key, value in parsed.specs.items():
        if key not in merged and value is not None:
            merged[key] = value
            changed = True
    if changed:
        product.specs = merged
    if not product.image_url and image_url:
        product.image_url = image_url


def find_or_create_product(
    db: Session, parsed: ParsedPart, image_url: str | None, store_id: int, title: str
) -> tuple[Product, bool]:
    candidates = db.scalars(
        select(Product).where(Product.category == parsed.category, Product.match_key == parsed.key)
    ).all()
    listed: dict[int, list[str]] = {}  # what this store already sells under each candidate
    for product_id, other in db.execute(
        select(Offer.product_id, Offer.title).where(
            Offer.store_id == store_id, Offer.is_active, Offer.product_id.in_([p.id for p in candidates])
        )
    ):
        listed.setdefault(product_id, []).append(other)
    candidates = [p for p in candidates if not sold_separately(parsed.category, title, listed.get(p.id, []))]
    product = best_match(parsed, candidates)
    if product is not None:
        add_details(product, parsed, image_url)
        return product, False

    product = Product(
        category=parsed.category,
        brand=parsed.brand,
        name=parsed.name,
        match_key=parsed.key,
        specs=parsed.specs_with_internals(),
        image_url=image_url,
    )
    db.add(product)
    db.flush()  # assigns product.id
    return product, True
