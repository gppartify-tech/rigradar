"""Scrape pipeline (matching, history, stale offers) and wishlist price alerts."""
from decimal import Decimal

from sqlalchemy import delete, func, select

from app.models import Notification, Offer, PriceHistory, Product, Store, User, WishlistItem
from app.scraping import runner
from app.scraping.base import ScrapeResult
from app.scraping.rematch import needs_rematch, rematch_all
from tests.conftest import item, scrape_into


def test_same_product_from_two_stores_is_merged(catalog):
    db = catalog
    r5 = db.scalar(select(Product).where(Product.match_key == "cpu|amd|ryzen 5 7600"))
    assert r5.offer_count == 2
    assert r5.best_price == Decimal("145.000")  # CompuJordan is cheaper than iGeek's 149
    gpu = db.scalar(select(Product).where(Product.match_key == "gpu|asus|rtx 5060|8"))
    assert gpu.offer_count == 2
    assert gpu.best_price == Decimal("469.000")  # the out-of-stock 479 offer is ignored
    assert gpu.in_stock is True


def test_price_change_creates_history_and_previous_price(catalog):
    db = catalog
    scrape_into(db, "compujordan", [
        item("100", "AMD Ryzen 5 7600 Desktop Processor", "cpu", 135),
        item("101", "ASUS Dual GeForce RTX 5060 OC Edition 8GB GDDR7 - Graphics Card", "gpu", 479, in_stock=False),
        item("102", "Kingston NV3 1TB PCIe 4.0 NVMe M.2 SSD", "storage", 85),
    ])
    offer = db.scalar(select(Offer).where(Offer.store_sku == "100"))
    assert offer.price == Decimal("135.000") and offer.previous_price == Decimal("145.000")
    assert db.scalar(select(func.count()).where(PriceHistory.offer_id == offer.id)) == 2
    unchanged = db.scalar(select(Offer).where(Offer.store_sku == "102"))
    assert db.scalar(select(func.count()).where(PriceHistory.offer_id == unchanged.id)) == 1


def test_offer_missing_from_complete_category_becomes_inactive(catalog):
    db = catalog
    scrape_into(db, "compujordan", [item("100", "AMD Ryzen 5 7600 Desktop Processor", "cpu", 145)],
                categories={"cpu", "gpu", "storage"})
    ssd = db.scalar(select(Offer).where(Offer.store_sku == "102"))
    assert ssd.is_active is False


def _wish(db, product, target=None, user_id=None):
    if user_id is None:
        user = User(email="w@example.com", username="w", display_name="w", password_hash="x")
        db.add(user)
        db.flush()
        user_id = user.id
    wi = WishlistItem(user_id=user_id, product_id=product.id, target_price=target,
                      price_when_added=product.best_price, was_in_stock=product.in_stock)
    db.add(wi)
    db.commit()
    return wi


def test_target_price_alert_fires_once_and_rearms(catalog):
    db = catalog
    r5 = db.scalar(select(Product).where(Product.match_key == "cpu|amd|ryzen 5 7600"))
    wi = _wish(db, r5, target=Decimal("140"))
    cpu_items = lambda price: [item("100", "AMD Ryzen 5 7600 Desktop Processor", "cpu", price)]  # noqa: E731

    scrape_into(db, "compujordan", cpu_items(139), categories=set())  # drops below target
    notes = db.scalars(select(Notification)).all()
    assert [n.kind for n in notes] == ["target_reached"]
    assert "139" in notes[0].body

    scrape_into(db, "compujordan", cpu_items(138), categories=set())  # tiny further drop: no spam
    assert db.scalar(select(func.count(Notification.id))) == 1

    scrape_into(db, "compujordan", cpu_items(150), categories=set())  # back above target (iGeek 149)
    db.refresh(wi)
    assert wi.alert_armed is True
    scrape_into(db, "compujordan", cpu_items(129), categories=set())  # below again -> second alert
    assert db.scalar(select(func.count(Notification.id))) == 2


def test_back_in_stock_alert(db):
    scrape_into(db, "igeek", [item("x1", "AMD Ryzen 9 9950X Processor", "cpu", 499, in_stock=False)])
    product = db.scalar(select(Product))
    _wish(db, product)
    scrape_into(db, "igeek", [item("x1", "AMD Ryzen 9 9950X Processor", "cpu", 489, in_stock=True)])
    kinds = [n.kind for n in db.scalars(select(Notification))]
    assert "back_in_stock" in kinds


def test_a_store_with_two_titles_sells_two_products(db):
    scrape_into(db, "oriental", [
        item("a", "NZXT H7 Flow Mid Tower Gaming Case", "case", 80),
        item("b", "NZXT H7 Flow RGB Mid Tower Gaming Case", "case", 95),
        item("t", "Intel Core i5-13400F Processor (Tray)", "cpu", 99),
        item("x", "Intel Core i5-13400F Processor Box", "cpu", 109),
    ])
    scrape_into(db, "igeek", [item("c", "NZXT H7 Flow RGB Mid-Tower Gaming Case", "case", 90)])
    cases = db.scalars(select(Product).where(Product.category == "case")).all()
    assert sorted(p.offer_count for p in cases) == [1, 2]  # the other store still joins one of them
    assert max(cases, key=lambda p: p.offer_count).best_price == 90
    cpus = db.scalars(select(Product).where(Product.category == "cpu")).all()
    assert [len(p.offers) for p in cpus] == [2]  # tray and box stay together
    rematch_all(db)
    db.commit()
    assert sorted(p.offer_count for p in db.scalars(select(Product).where(Product.category == "case"))) == [1, 2]


def test_rematch_splits_a_wrong_merge_and_keeps_ids(db):
    """Data grouped by older rules is regrouped; ids, wishlists and links survive."""
    scrape_into(db, "igeek", [item("k", "ASUS Prime B760M-K D4 mATX Motherboard", "motherboard", 99)])
    scrape_into(db, "oriental", [item("r", "ASUS PRIME B760M-R D4 mATX Motherboard", "motherboard", 89)])
    k, r = (db.scalar(select(Offer).where(Offer.store_sku == sku)) for sku in ("k", "r"))
    wrong, right = db.get(Product, k.product_id), db.get(Product, r.product_id)
    # Put the database in the old state: both offers on one product, made by older rules.
    r.product_id = wrong.id
    db.flush()
    db.execute(delete(Product).where(Product.id == right.id))
    wrong.specs = {key: value for key, value in wrong.specs.items() if key != "_rules"}
    db.commit()
    wish = _wish(db, wrong, target=Decimal("95"))
    assert needs_rematch(db)

    report = rematch_all(db)
    db.commit()

    assert report["new_products"] == 1 and not needs_rematch(db)
    assert k.product_id == wrong.id == wish.product_id  # the named product keeps its id and its follower
    assert r.product_id != wrong.id
    db.refresh(wrong)
    assert (wrong.best_price, wrong.lowest_price_ever, wrong.offer_count) == (Decimal("99.000"), Decimal("99.000"), 1)


def test_rematch_joins_products_and_moves_the_wishlist(db):
    scrape_into(db, "igeek", [item("a", "Gigabyte B760M H DDR4 Motherboard", "motherboard", 99)])
    scrape_into(db, "oriental", [item("b", "GIGABYTE B760M H DDR4, Intel LGA 1700 MotherBoard", "motherboard", 79)])
    a, b = (db.scalar(select(Offer).where(Offer.store_sku == sku)) for sku in ("a", "b"))
    assert a.product_id == b.product_id
    # Old state: the second offer sits on its own product, which somebody follows.
    old = db.get(Product, a.product_id)
    twin = Product(category=old.category, brand=old.brand, name="Old twin", match_key=old.match_key, specs={})
    db.add(twin)
    db.flush()
    b.product_id = twin.id
    db.commit()
    wish, twin_id = _wish(db, twin), twin.id

    report = rematch_all(db)
    db.commit()

    assert report["removed_products"] == 1
    assert db.get(Product, twin_id) is None
    assert a.product_id == b.product_id == wish.product_id == old.id


def test_a_failed_scrape_does_not_count_as_a_price_check(db, monkeypatch):
    results = []

    class Browser:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    class Scraper:
        def scrape(self, browser, only=None):
            return results.pop(0)

    monkeypatch.setattr(runner, "PoliteBrowser", Browser)
    monkeypatch.setattr(runner, "get_scraper", lambda slug: Scraper())

    def checked_at():
        db.expire_all()
        return db.scalar(select(Store.last_scraped_at).where(Store.slug == "igeek"))

    results.append(ScrapeResult(items=[], errors=["no products found"]))
    assert runner.run_scrape("igeek")["status"] == "failed"
    assert checked_at() is None

    results.append(ScrapeResult(items=[item("c1", "Intel Core i5-14400F LGA1700", "cpu", 139)], completed_categories={"cpu"}))
    assert runner.run_scrape("igeek")["status"] == "success"
    first = checked_at()
    assert first is not None

    results.append(ScrapeResult(items=[], blocked=True, errors=["403"]))
    assert runner.run_scrape("igeek")["status"] == "failed"
    assert checked_at() == first
