"""Re-run product matching on the offers already in the database - no scraping needed.

Runs by itself at start-up when the matching rules changed (RULES_VERSION), or by hand:
python -m app.cli rematch

Product ids stay the same wherever possible, because wishlists, marketplace links, notifications
and the builds saved in visitors' browsers all point at them.
"""
from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models import Listing, Notification, Offer, PriceHistory, Product, WishlistItem
from app.scraping.matching import add_details, best_match, sold_separately
from app.scraping.normalize import RULES_VERSION, parse_part
from app.scraping.pipeline import refresh_products


def needs_rematch(db: Session) -> bool:
    """True when some product was grouped by older matching rules."""
    version = Product.specs["_rules"].as_string()
    return db.scalar(select(Product.id).where(version.is_distinct_from(str(RULES_VERSION))).limit(1)) is not None


def rematch_all(db: Session) -> dict:
    products = {p.id: p for p in db.scalars(select(Product))}
    offers = list(db.scalars(select(Offer).order_by(Offer.store_id, Offer.id)))
    parsed = {o.id: parse_part(o.title, o.category, products[o.product_id].brand) for o in offers}
    # Listed offers go before delisted ones; among them, those that carry their product's name go
    # first, so that group keeps the product's id.
    offers.sort(key=lambda o: (not o.is_active, parsed[o.id] is None or parsed[o.id].name != products[o.product_id].name))

    groups: dict[str, list[Product]] = {}  # match key -> products rebuilt so far
    kept: set[int] = set()  # ids of old products that are in use again
    moved_to: dict[int, int] = {}  # old id -> where its first offer went
    lost_offers: set[int] = set()
    result: set[Product] = set()
    listed: dict[tuple[int, int], list[str]] = {}  # (product id, store id) -> titles on sale there
    created = dropped = 0

    for offer in offers:
        part = parsed[offer.id]
        old = products[offer.product_id]
        if part is None:  # a title the new rules reject - drop it with its history
            db.delete(offer)
            lost_offers.add(old.id)
            dropped += 1
            continue
        candidates = groups.setdefault(part.key, [])
        product = best_match(part, [
            p for p in candidates
            if not (offer.is_active and sold_separately(part.category, offer.title, listed.get((p.id, offer.store_id), [])))
        ])
        if product is not None:
            add_details(product, part, offer.image_url)
        else:
            is_new = old.id in kept
            if is_new:
                product = Product(image_url=offer.image_url)
                db.add(product)
                created += 1
            else:
                product = old
                kept.add(old.id)
            product.category, product.brand, product.name = part.category, part.brand, part.name
            product.match_key, product.specs = part.key, part.specs_with_internals()
            product.lowest_price_ever = None  # recomputed from the history below
            if is_new:
                db.flush()  # assigns its id
            candidates.append(product)
        if product.id != old.id:
            moved_to.setdefault(old.id, product.id)
            lost_offers.add(old.id)
            offer.product_id = product.id
        result.add(product)
        if offer.is_active:
            listed.setdefault((product.id, offer.store_id), []).append(offer.title)
    db.flush()

    # A product that lost offers may still show the other variant's picture.
    for product in result:
        if product.id in lost_offers:
            db.refresh(product, ["offers"])
            product.image_url = next((o.image_url for o in product.offers if o.image_url), product.image_url)

    # Old products with no offers left: hand their wishlists and links to where the offers went.
    gone = set(products) - kept
    for item in db.scalars(select(WishlistItem).where(WishlistItem.product_id.in_(gone))).all():
        target = moved_to.get(item.product_id)
        clash = target and db.scalar(
            select(WishlistItem).where(WishlistItem.user_id == item.user_id, WishlistItem.product_id == target)
        )
        if target is None or clash:
            db.delete(item)
        else:
            item.product_id = target
        db.flush()
    for old_id in gone & set(moved_to):
        new_id = moved_to[old_id]
        db.execute(update(Listing).where(Listing.product_id == old_id).values(product_id=new_id))
        db.execute(
            update(Notification)
            .where(Notification.product_id == old_id)
            .values(product_id=new_id, link=func.replace(Notification.link, f"/product/{old_id}", f"/product/{new_id}"))
        )
    db.execute(delete(Product).where(Product.id.in_(gone)))
    db.flush()
    db.expire_all()
    ids = {p.id for p in result}
    refresh_products(db, ids)

    # Lowest price ever, from the full history of each product's offers.
    db.flush()
    lows = db.execute(
        select(Offer.product_id, func.min(PriceHistory.price))
        .join(PriceHistory, PriceHistory.offer_id == Offer.id)
        .where(PriceHistory.in_stock.is_(True), PriceHistory.price.is_not(None))
        .group_by(Offer.product_id)
    ).all()
    if lows:  # one batch: a statement per product takes minutes on the full catalogue
        db.execute(update(Product), [{"id": product_id, "lowest_price_ever": low} for product_id, low in lows])
    return {
        "offers": len(offers) - dropped, "dropped_offers": dropped, "products": len(ids),
        "new_products": created, "removed_products": len(gone),
    }
