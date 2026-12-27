"""User shops: create, link items, public page, permissions."""
import io

from PIL import Image

from tests.conftest import register

ITEM = {"title": "Logitech G502 mouse", "category": "mouse", "condition": "good", "price": 20}


def _shop(client, headers, **extra):
    return client.post("/api/shops", json={"name": "Sami's PC Shop", **extra}, headers=headers)


def test_shop_links_items_and_is_public(client):
    sami = register(client, "sami")
    old = client.post("/api/listings", json=ITEM, headers=sami).json()
    assert old["shop"] is None
    shop = _shop(client, sami, city="Amman", phone="0790000000", website="myshop.jo").json()
    assert shop["slug"] == "samis-pc-shop" and shop["website"] == "https://myshop.jo"
    assert shop["item_count"] == 1  # the listing sami already had was moved in
    # new items go to the shop by default, unless the seller says no
    client.post("/api/listings", json={**ITEM, "title": "AOC 24G4 monitor", "category": "monitor"}, headers=sami)
    personal = client.post("/api/listings", json={**ITEM, "title": "My old desk", "category": "other", "in_shop": False}, headers=sami).json()
    assert personal["shop"] is None

    # another visitor (not logged in) opens the shop and sees everything it sells
    page = client.get("/api/shops/samis-pc-shop").json()
    assert page["item_count"] == 2 and page["owner"]["username"] == "sami"
    assert {c["slug"]: c["count"] for c in page["categories"]} == {"monitor": 1, "mouse": 1}
    assert page["phone"] is None and page["has_phone"] is True and page["unlinked_count"] == 0
    items = client.get("/api/listings", params={"shop": "samis-pc-shop"}).json()
    assert {i["title"] for i in items["items"]} == {"Logitech G502 mouse", "AOC 24G4 monitor"}
    assert all(i["shop"]["slug"] == "samis-pc-shop" for i in items["items"])
    only_mice = client.get("/api/listings", params={"shop": "samis-pc-shop", "category": "mouse"}).json()
    assert only_mice["total"] == 1

    # logged-in users also see the phone number, like for any seller
    lina = register(client, "lina")
    assert client.get("/api/shops/samis-pc-shop", headers=lina).json()["phone"] == "0790000000"
    directory = client.get("/api/shops").json()
    assert directory["total"] == 1 and directory["items"][0]["item_count"] == 2 and "phone" not in directory["items"][0]
    assert client.get("/api/users/sami").json()["shop"]["slug"] == "samis-pc-shop"
    assert client.get("/api/auth/me", headers=sami).json()["shop"]["name"] == "Sami's PC Shop"


def test_move_items_in_and_out(client):
    sami = register(client, "sami")
    one = client.post("/api/listings", json=ITEM, headers=sami).json()
    assert client.patch(f"/api/listings/{one['id']}", json={"in_shop": True}, headers=sami).status_code == 422  # no shop yet
    shop = _shop(client, sami, add_existing_listings=False).json()
    assert shop["item_count"] == 0 and shop["unlinked_count"] == 1
    assert client.patch(f"/api/listings/{one['id']}", json={"in_shop": True}, headers=sami).json()["shop"]["slug"] == shop["slug"]
    assert client.patch(f"/api/listings/{one['id']}", json={"in_shop": False}, headers=sami).json()["shop"] is None
    assert client.post(f"/api/shops/{shop['slug']}/add-listings", headers=sami).json()["item_count"] == 1
    client.patch(f"/api/listings/{one['id']}", json={"status": "sold"}, headers=sami)
    page = client.get(f"/api/shops/{shop['slug']}").json()
    assert (page["item_count"], page["sold_count"]) == (0, 1)
    # deleting the shop keeps the items
    assert client.delete(f"/api/shops/{shop['slug']}", headers=sami).status_code == 204
    assert client.get(f"/api/listings/{one['id']}", headers=sami).json()["shop"] is None
    assert client.get(f"/api/shops/{shop['slug']}").status_code == 404


def test_shop_rules(client):
    sami, lina = register(client, "sami"), register(client, "lina")
    assert client.post("/api/shops", json={"name": "No login"}).status_code == 401
    assert _shop(client, sami).status_code == 201
    assert _shop(client, sami).status_code == 409  # one shop per user
    assert _shop(client, lina).json()["slug"] == "samis-pc-shop-2"  # same name, different address
    # only the owner can change a shop
    for call in (client.patch("/api/shops/samis-pc-shop", json={"name": "Hacked"}, headers=lina),
                 client.delete("/api/shops/samis-pc-shop", headers=lina),
                 client.post("/api/shops/samis-pc-shop/add-listings", headers=lina)):
        assert call.status_code == 403
    for bad in ({"website": "javascript:alert(1)"}, {"website": "not a site"}, {"city": "Paris"}, {"name": "  "}):
        assert client.patch("/api/shops/samis-pc-shop", json=bad, headers=sami).status_code == 422, bad
    renamed = client.patch("/api/shops/samis-pc-shop", json={"name": "New name", "description": "Hi"}, headers=sami).json()
    assert renamed["name"] == "New name" and renamed["slug"] == "samis-pc-shop"  # links keep working


def test_shop_slug_for_arabic_and_reserved_names(client):
    omar, lina = register(client, "omar_n"), register(client, "lina")
    assert client.post("/api/shops", json={"name": "متجر عمر للكمبيوتر"}, headers=omar).json()["slug"] == "omar-n"
    assert client.post("/api/shops", json={"name": "New"}, headers=lina).json()["slug"] == "new-2"


def test_shop_pictures(client):
    sami = register(client, "sami")
    _shop(client, sami)
    buffer = io.BytesIO()
    Image.new("RGB", (900, 500), "navy").save(buffer, "PNG")
    for kind in ("logo", "cover"):
        out = client.post(f"/api/shops/samis-pc-shop/{kind}", files={"file": ("a.png", buffer.getvalue(), "image/png")}, headers=sami)
        assert out.status_code == 200 and out.json()[f"{kind}_url"].startswith("/uploads/shops/")
    fake = client.post("/api/shops/samis-pc-shop/logo", files={"file": ("a.png", b"not an image", "image/png")}, headers=sami)
    assert fake.status_code == 400
    assert client.post("/api/shops/samis-pc-shop/banner", files={"file": ("a.png", buffer.getvalue(), "image/png")}, headers=sami).status_code == 404


def test_demo_shops_are_added_to_an_existing_site(client, db):
    from app.seed import seed_demo_shops, seed_demo_users

    seed_demo_users(db)
    first = seed_demo_shops(db)
    db.commit()
    assert first["shops"] == 2
    assert "skipped" in seed_demo_shops(db)
    page = client.get("/api/shops/omars-pc-corner").json()
    assert page["item_count"] >= 5


def test_snapshot_only_fills_missing_categories(db, tmp_path):
    """A site that already tracks CPUs gets the new accessory categories, and nothing else changes."""
    from sqlalchemy import func, select

    from app.models import Offer, Product
    from app.seed import export_snapshot, import_snapshot
    from tests.conftest import item, scrape_into

    cpu = item("c1", "AMD Ryzen 5 7600 AM5", "cpu", 149)
    mouse = item("a1", "Logitech G502 HERO Wired Gaming Mouse", "mouse", 35)
    scrape_into(db, "igeek", [cpu, mouse])
    export_snapshot(db, tmp_path / "snap.json.gz")
    db.delete(db.scalar(select(Product).where(Product.category == "mouse")))
    db.scalar(select(Offer).where(Offer.store_sku == "c1")).price = 99  # a newer live price
    db.commit()
    assert import_snapshot(db, tmp_path / "snap.json.gz")["products"] == 1
    db.commit()
    assert dict(db.execute(select(Product.category, func.count()).group_by(Product.category)).all()) == {"cpu": 1, "mouse": 1}
    assert db.scalar(select(Offer.price).where(Offer.store_sku == "c1")) == 99


def test_search_finds_items_by_name_shop_or_seller(client):
    sami = register(client, "sami")
    _shop(client, sami)
    client.post("/api/listings", json=ITEM, headers=sami)
    for q in ("g502", "sami's pc shop", "sami"):
        found = client.get("/api/listings", params={"q": q}).json()
        assert [i["title"] for i in found["items"]] == ["Logitech G502 mouse"], q
    assert client.get("/api/listings", params={"q": "nothing-like-this"}).json()["total"] == 0
