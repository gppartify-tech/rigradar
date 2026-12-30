"""Parsers (on real saved store pages), robots.txt rules, title normalisation and matching."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from app.scraping import compujordan, igeek, oriental
from app.scraping.base import parse_price, strip_query
from app.models import Product
from app.scraping.matching import is_same_part, words_match
from app.scraping.normalize import detect_brand, parse_part
from app.scraping.robots import RobotsRules

FIXTURES = Path(__file__).parent / "fixtures"


# ----------------------------------------------------------------------------- helpers
@pytest.mark.parametrize("text, expected", [
    ("JOD 1,599.00", Decimal("1599.00")), ("JOD 27.00", Decimal("27.00")), ("2199", Decimal("2199")),
    ("0.000", None), ("", None), (None, None), ("Call for price", None),
])
def test_parse_price(text, expected):
    assert parse_price(text) == expected


def test_strip_query():
    assert strip_query("https://compujordan.com/x/item?limit=100") == "https://compujordan.com/x/item"


# ----------------------------------------------------------------------------- parsers
def test_compujordan_parser():
    html = (FIXTURES / "compujordan_category.html").read_text(encoding="utf-8")
    items, pages = compujordan.parse_category_page(html, "gpu", "https://compujordan.com")
    assert pages == 1
    assert len(items) == 6
    first = items[0]
    assert first.store_sku == "2911"
    assert first.title.startswith("ARKTEK Cyclops GeForce GT 610")
    assert first.price == Decimal("39.00") and first.in_stock is True
    assert "?" not in first.url  # tracking/limit query removed
    sale = items[1]
    assert sale.price == Decimal("379.00") and sale.old_price == Decimal("419.00")
    assert items[2].in_stock is False  # "Out Of Stock" label
    assert items[-1].in_stock is None  # neither a button nor a label


@pytest.mark.parametrize("url, kept", [
    ("https://os-jo.com/some-graphics-card?sort=price&page=2", "https://os-jo.com/some-graphics-card"),
    ("https://os-jo.com/product/product?product_id=10759", "https://os-jo.com/product/product?product_id=10759"),
    ("https://os-jo.com/product/product?path=59&product_id=7&limit=100",
     "https://os-jo.com/product/product?product_id=7"),
    ("https://compujordan.com/index.php?route=product/product&product_id=7&sort=price",
     "https://compujordan.com/index.php?route=product/product&product_id=7"),
])
def test_product_address_keeps_the_number_it_needs(url, kept):
    assert strip_query(url) == kept


def test_oriental_parser():
    html = (FIXTURES / "oriental_category.html").read_text(encoding="utf-8")
    items, next_url = oriental.parse_category_page(html, "cpu", "https://os-jo.com")
    assert next_url == "https://os-jo.com/cpu-prossesors?page=2"
    assert len(items) == 5
    assert all(i.price and i.in_stock for i in items)
    assert items[0].brand_hint == "AMD"
    assert items[0].old_price is not None and items[0].old_price > items[0].price


def test_oriental_keeps_product_id_links():
    """Without a readable address the query IS the address; dropping it broke "Visit store"."""
    html = (FIXTURES / "oriental_no_slug_cards.html").read_text(encoding="utf-8")
    items, _ = oriental.parse_category_page(html, "headset", "https://os-jo.com")
    assert [i.url for i in items] == [
        "https://os-jo.com/product/product?product_id=10233",
        "https://os-jo.com/product/product?product_id=10692",
    ]


def test_igeek_parser():
    data = json.loads((FIXTURES / "igeek_collection.json").read_text(encoding="utf-8"))
    items = igeek.parse_products_json(data, "cpu", "https://igeekjo.com")
    assert len(items) == 5
    assert items[0].price == Decimal("269.000") and items[0].in_stock
    assert items[0].url.startswith("https://igeekjo.com/products/")
    assert items[2].in_stock is False  # available: false
    showroom = items[3]  # price 0.000 = "showroom only"
    assert showroom.price is None and showroom.in_stock is False
    assert items[4].old_price is None  # bogus compare_at_price lower than the price is ignored


# ----------------------------------------------------------------------------- robots.txt
ROBOTS = """
User-agent: Amazonbot
Disallow: /

User-agent: *
Disallow: /admin/
Disallow: */search?*
Disallow: /*?page=
Allow: /*?page=1$
Disallow: /checkout$
"""


@pytest.mark.parametrize("url, allowed", [
    ("https://x.jo/graphics-cards", True),
    ("https://x.jo/admin/login", False),
    ("https://x.jo/index.php/search?q=rtx", False),
    ("https://x.jo/gpus?page=2", False),
    ("https://x.jo/gpus?page=1", True),       # longer Allow rule wins
    ("https://x.jo/checkout", False),
    ("https://x.jo/checkout/step2", True),    # "$" anchors the end
])
def test_robots_rules(url, allowed):
    assert RobotsRules(ROBOTS).can_fetch("PartifyBot", url) is allowed


def test_robots_named_group_overrides_star():
    rules = RobotsRules(ROBOTS)
    assert rules.can_fetch("Amazonbot", "https://x.jo/graphics-cards") is False


# ----------------------------------------------------------------------------- normalisation
@pytest.mark.parametrize("title, key, specs", [
    ("AMD Ryzen 7 7800X3D Processor – 8 Cores, 96MB Cache, Up to 5.0GHz, AM5, Tray",
     "cpu|amd|ryzen 7 7800x3d", {"socket": "AM5", "cores": 8, "packaging": "Tray"}),
    ("Intel Core i7-14700KF – 14th Gen Unlocked CPU Processor, 20 Cores",
     "cpu|intel|core i7-14700kf", {"socket": "LGA1700", "igpu": False}),
    ("Intel Core Ultra 5 250KF Plus Processor (Series 2) LGA1851",
     "cpu|intel|core ultra 5 250kf plus", {"socket": "LGA1851"}),
])
def test_parse_cpu(title, key, specs):
    part = parse_part(title, "cpu")
    assert part.key == key
    for k, v in specs.items():
        assert part.specs[k] == v


def test_parse_gpu_variants():
    a = parse_part("ASUS TUF Gaming GeForce RTX 4060 Ti 8GB GDDR6 OC Edition", "gpu")
    b = parse_part("ASUS TUF-RTX4060TI-O8G-GAMING", "gpu")
    assert a.key == "gpu|asus|rtx 4060 ti|8"
    assert a.specs["chip"] == "RTX 4060 Ti" and a.specs["score"] > 0
    assert b.specs["chip"] == "RTX 4060 Ti"
    bare = parse_part("Msi Nvidia Geforce 1650 Super 4gb Ventus Xs Oc Gddr6", "gpu")
    assert bare.specs["chip"] == "GTX 1650 Super"
    assert "mod:max" in parse_part("GIGABYTE GeForce RTX 5060 EAGLE MAX OC 8GB", "gpu").flags


def test_parse_motherboard():
    part = parse_part("MSI PRO B760M-A WIFI DDR4 Motherboard", "motherboard")
    assert part.specs["socket"] == "LGA1700" and part.specs["memory_type"] == "DDR4"
    assert part.specs["form_factor"] == "Micro-ATX" and part.specs["wifi"] is True
    am5 = parse_part("ASUS TUF GAMING B650-PLUS", "motherboard")
    assert am5.specs["memory_type"] == "DDR5" and am5.specs["form_factor"] == "ATX"


def test_parse_ram_storage_psu_case_cooler():
    ram = parse_part("G.Skill Trident Z5 RGB 32GB (2x16GB) DDR5 6000MHz CL30", "ram")
    assert ram.brand == "G.Skill"
    assert (ram.specs["capacity_gb"], ram.specs["modules"], ram.specs["speed_mhz"]) == (32, 2, 6000)
    ssd = parse_part("Samsung 990 PRO 2TB PCIe 4.0 NVMe M.2 SSD", "storage")
    assert ssd.specs["storage_type"] == "NVMe SSD" and ssd.specs["capacity_gb"] == 2000
    sata = parse_part("Kingston 1024G SSD KC600 SATA3 2.5\"", "storage")
    assert sata.specs["storage_type"] == "SATA SSD" and sata.specs["capacity_gb"] == 1000
    psu = parse_part("Corsair RM850e 850W 80 PLUS Gold Fully Modular", "psu")
    assert psu.specs["wattage"] == 850 and psu.specs["efficiency"] == "80+ Gold" and psu.specs["modular"] == "Full"
    case = parse_part("Jonsbo D31 Mini-ITX Case", "case")
    assert case.specs["supports"] == ["Mini-ITX"]
    aio = parse_part("NZXT Kraken Elite 360 RGB All-In-One 360mm Liquid CPU Cooler", "cooler")
    assert aio.specs["cooler_type"] == "Liquid" and aio.specs["radiator_mm"] == 360


@pytest.mark.parametrize("title, category", [
    ("Kingston XS1000 1TB External Portable SSD USB-C", "storage"),
    ("Kingston FURY 16GB DDR5 SODIMM Laptop Memory", "ram"),
    ("Lian Li UNI Fan CL Wireless 120 - Triple Pack", "cooler"),
    ("Thermal Grizzly Kryonaut Thermal Paste 1g", "cooler"),
    ("APC Back-UPS 650VA UPS", "psu"),
])
def test_non_parts_are_rejected(title, category):
    assert parse_part(title, category) is None


def test_brand_detection_ignores_socket_mentions():
    assert detect_brand("Arctic Freezer 36 for Intel & AMD", "cooler") == "Arctic"
    assert detect_brand("ASUS ROG Strix GeForce RTX 5080", "gpu") == "ASUS"


def test_words_match_rules():
    assert words_match("tuf oc", "tuf", 85)[0] is False          # OC and non-OC are different cards
    assert words_match("strix lc", "strix lc fans", 87)[0] is True   # one title just says more
    assert words_match("oc", "windforce oc", 85)[0] is False     # "OC" alone says nothing
    assert words_match("prime", "tuf", 85)[0] is False


def test_same_part_from_two_stores_has_same_identity():
    a = parse_part("ASUS PRIME GeForce RTX 5060 8GB GDDR7 OC Edition Graphics Card – DLSS 4", "gpu")
    b = parse_part("ASUS PRIME GeForce RTX 5060 OC Edition 8GB GDDR7 - Graphics Card", "gpu")
    assert a.key == b.key and a.codes == b.codes and a.flags == b.flags
    assert words_match(a.words, b.words, 85)[0]
    c = parse_part("Lian Li LANCOOL 3 Mesh Mid Tower Case", "case")
    d = parse_part("Lian Li LANCOOL II Mesh C Mid-Tower Case", "case")
    assert c.codes != d.codes  # Lancool 3 is not Lancool II


# Real store titles that were once joined into one product although they are different things.
@pytest.mark.parametrize("a, b, category", [
    ("ASUS Prime B760M-K D4 mATX Motherboard", "ASUS PRIME B760M-R D4, Intel 14th Series, LGA 1700/DDR4", "motherboard"),
    ("ASUS Prime H610M-K DDR5 Motherboard", "ASUS Prime H610M-K ARGB DDR5 Motherboard", "motherboard"),
    ("MSI GeForce RTX 5070 SHADOW 2X OC 12GB GDDR7", "MSI GeForce RTX 5070 12G Shadow 3X OC GDDR7", "gpu"),
    ("Asus ROG Strix Helios GX601 Gaming Case", "Asus ROG Strix Helios GX601 GUNDAM Edition RGB Mid-Tower", "case"),
    ("Glorious Model D Wired Gaming Mouse Glossy White", "Glorious Model D (Matte White) Gaming Mouse", "mouse"),
    ("HyperX Predator 8GB DDR4 3200MHz Desktop Memory (Non RGB)", "HyperX Predator 8GB DDR4 3200MHz RGB Desktop Memory", "ram"),
    ('Samsung 860 EVO (2.5") 500GB SSD', "Samsung 860 EVO SATA M.2 SSD 500GB", "storage"),
    ('LG 27G550B-B UltraGear FHD IPS Monitor 300Hz', 'LG 27G550B-W 27" FHD IPS Gaming Monitor 300Hz', "monitor"),
    ("Gigabyte B860M K DDR5 Motherboard – LGA1851", "GIGABYTE B860M H Intel Core Ultra (Series 2), LGA 1851/DDR5", "motherboard"),
    ("Seasonic FOCUS GM 750W 80+ Gold Semi-Modular", "Seasonic Focus GX Series 750w 80+ Gold Full Modular", "psu"),
    ("COOLER MASTER MasterBox TD500 MESH Black Mid Tower Gaming Case",
     "Cooler Master MasterBox TD500 Mesh ARGB Black Mid Tower Gaming Case + 650W 80+ Bronze Pre-Installed PSU", "case"),
    ("Asus Rog Strix Lc 240 //Aio Cooler, 12cm Fan", "ASUS ROG Strix LC 240 RGB AIO Liquid CPU Cooler", "cooler"),
    ("Asus Rog Strix Lc 240 rgb WE//Aio Cooler,Argb", "ASUS ROG Strix LC 240 RGB AIO Liquid CPU Cooler", "cooler"),
    ("ASUS TUF Gaming GeForce RTX 5070 Ti 16GB BTF White OC Edition", "ASUS TUF Gaming GeForce RTX 5070 Ti 16GB White OC Edition", "gpu"),
    ("Thermalright Assassin Spirit 120 Evo ARGB CPU Air Cooler", "Thermalright Assassin Spirit 120 Vision ARGB CPU Air Cooler", "cooler"),
    ("Thermalright Peerless Assassin 120 CPU Air Cooler", "Thermalright Peerless Assassin 120 Mini CPU Cooler", "cooler"),
    ("Thermalright Core Vision 360 ARGB CPU Liquid Cooler", "Thermalright Frozen Vision 360 ARGB CPU Liquid Cooler", "cooler"),
    ("Lian Li O11 Dynamic EVO Mid Tower Gaming Case", "Lian Li O11 Dynamic Mini (Black) Mini Tower Gaming Case", "case"),
    ("Kingston FURY Beast 16GB DDR5 5600MHz CL36", "Kingston FURY Beast 16GB DDR5 5600MHz CL40", "ram"),
    ("Cooler Master V750 750w Semi-Modular 80 PLUS Gold", "Cooler Master V750 750w Fully Modular 80 PLUS Gold", "psu"),
    ("Kingston NV3 1TB M.2 2280 NVMe SSD", "Kingston NV3 1TB M.2 2230 NVMe PCIe 4.0 SSD", "storage"),
])
def test_variants_stay_apart(a, b, category):
    assert _same(a, b, category) is False


# ... and the same thing worded differently by two stores, which must still be joined.
@pytest.mark.parametrize("a, b, category", [
    ("ASUS TUF Gaming GeForce RTX 5070 O12G Graphics Card – 12GB", "ASUS TUF Gaming GeForce RTX 5070 OC Edition 12GB GDDR7", "gpu"),
    ("Gigabyte B760M H DDR4 Motherboard (Rev. 1.0) – Intel LGA 1700", "GIGABYTE B760M H, Intel 13th 12th Series, LGA 1700/DDR4", "motherboard"),
    ("Cooler Master MWE 750 Bronze V2 750W Power Supply – 80 PLUS Bronze", "Cooler Master MWE 750 750w Bronze V2 80 PLUS certification", "psu"),
    ("ASUS ProArt PA602 E-ATX Mid Tower Gaming Case – 200mm Fans", "ASUS ProArt PA602 (Black) Mid Tower Premium Tempered Glass E-ATX Case", "case"),
    ('LG 27G550B-W 27" FHD IPS Gaming Monitor', 'LG 27G550B UltraGear 27" FHD IPS Monitor', "monitor"),
    ("GIGABYTE GeForce RTX 3060 WINDFORCE OC 12G", "GIGABYTE GeForce RTX 3060 WINDFORCE OC 12G 3X Fans", "gpu"),
    ("Gigabyte B760M DS3H DDR4 LGA1700", "Gigabyte B760M DS3H DDR4 Motherboard", "motherboard"),
    ("Cooler Master Hyper 622 Halo ARGB Dual Tower CPU Air Cooler – Black",
     "Cooler Master Hyper 622 Halo (Black) ARGB Dual Tower CPU Air Cooler w/ 6x Nickel Plated Heat Pipes", "cooler"),
])
def test_same_part_worded_differently(a, b, category):
    assert _same(a, b, category) is True


# ----------------------------------------------------------------------------- accessories
@pytest.mark.parametrize("a, b, same", [
    # monitors: brand + factory code, whatever else the title says
    ('LG 27U411A-B 27" U4 FHD IPS Monitor – 120Hz', "LG 27U411A-B 27 Inch FHD IPS 120Hz HDR10 Monitor with Slim Stand- Monitor", True),
    ('MSI MAG 275F E20 27" FHD Rapid IPS Gaming Monitor – 200Hz, 0.5ms',
     'MSI MAG 275F E20 27" FHD (1920 x 1080) Flat Gaming Monitor Rapid IPS, 200Hz, 0.5ms (GTG)', True),
    ('MSI MAG 272QP QD-OLED X50 26.5" WQHD – 500Hz', 'MSI MAG 272QP QD-OLED X24 26.5" WQHD – 240Hz', False),
    ('Samsung Odyssey G3 (AG320) 32" FHD 165Hz', 'Samsung Odyssey G3 (AG320) 24" FHD 165Hz', False),
    ('HP 27"- Full HD Curved Monitor', 'HP 27" Full-HD IPS LED Monitor', False),  # no code: never merged
])
def test_monitor_matching(a, b, same):
    assert _same(a, b, "monitor") is same


@pytest.mark.parametrize("a, b, category, same", [
    ("Logitech G PRO X Superlight 2 Wireless Gaming Mouse – HERO 2 Sensor, 60g",
     "Logitech G PRO X SUPERLIGHT 2 (Black) Wireless Lightspeed Gaming Mouse, Lightweight 60g, 8K Polling", "mouse", True),
    ("Logitech G PRO X SUPERLIGHT 2 Wireless Gaming Mouse", "Logitech G PRO X SUPERLIGHT 2 SE Wireless Gaming Mouse", "mouse", False),
    ("Logitech G PRO X SUPERLIGHT 2c Wireless Mouse – Pink", "Logitech G PRO X SUPERLIGHT Wireless Mouse - Magenta", "mouse", False),
    ("Logitech G703 Wireless Mouse - White", "Logitech G703 Wireless Mouse - Black", "mouse", False),
    ("SteelSeries Rival 3 Wired Gaming Mouse", "SteelSeries Rival 3 Wireless Gaming Mouse", "mouse", False),
    ("Logitech G915 X LIGHTSPEED TKL Wireless Gaming Keyboard – Black",
     "Logitech G915 X LIGHTSPEED TKL Wireless Gaming Keyboard – Low-Profile, Tri-Mode, LIGHTSYNC RGB", "keyboard", True),
    ("Cooler Master CK550 V2 Mechanical Keyboard – RGB, Brown Switch",
     "Cooler Master CK550 V2 Mechanical Keyboard – RGB, Red Switch", "keyboard", False),
    ("Glorious GMMK Full Size Modular Gaming Keyboard", "Glorious GMMK Modular Gaming Keyboard – TKL", "keyboard", False),
    ("Attack Shark X68 Pro HE Tri-Mode Keyboard", "ATTACK SHARK X98 PRO Wireless Gaming Keyboard, Tri-Mode", "keyboard", False),
    ("HAVIT H628BT WIRELESS FOLDABLE HEADPHONE -ADJUSTABLE", "Havit H628BT Wireless Foldable Headset – Bluetooth, Black", "headset", True),
    ("SteelSeries Arctis Nova 5P Wireless", "SteelSeries Arctis Nova 7X Wireless Gen 2 Gaming Headset", "headset", False),
    ("USB Flexible Keyboard", "USB Flexible Keyboard", "keyboard", False),
])
def test_accessory_matching(a, b, category, same):
    assert _same(a, b, category) is same


def _same(a: str, b: str, category: str) -> bool:
    x, y = parse_part(a, category), parse_part(b, category)
    stored = Product(category=category, match_key=y.key, specs=y.specs_with_internals())
    return is_same_part(x, stored)[0]


def test_accessory_specs():
    mon = parse_part('LG 34U640B-B UltraWide U6 Curved | WQHD 21:9 144Hz, USB Type-C', "monitor")
    assert (mon.brand, mon.specs["size_in"], mon.specs["refresh_hz"], mon.specs["curved"]) == ("LG", 34, 144, True)
    assert parse_part('Gigabyte AORUS FO27Q3 27" QD-OLED QHD – 360Hz', "monitor").specs["panel"] == "OLED"
    mouse = parse_part("Fantech Blake S WGC5S Wireless Mouse – 12000 DPI, White", "mouse")
    assert mouse.specs["connection"] == "Wireless" and mouse.specs["dpi"] == 12000 and mouse.specs["color"] == "White"
    kb = parse_part("Redragon K617 Fizz 60% RGB Wired Mechanical Gaming Keyboard – Red Switches, White/Pink", "keyboard")
    assert (kb.specs["layout"], kb.specs["switch"], kb.specs["color"]) == ("60%", "Red", "White/Pink")
    # HyperX is its own brand for headsets (for RAM and SSDs it still means Kingston)
    assert parse_part("HyperX Cloud III S Wireless Gaming Headset", "headset").brand == "HyperX"


@pytest.mark.parametrize("title, category", [
    ("NB North Bayou G40 Gas Spring Arm 22-40 inch Screen Desktop Monitor", "monitor"),
    ("HUION Kamvas Pro 13 Drawing Tablet 13.3 inch", "monitor"),
    ("Fantech ATO MP90S Deskmat Mouse Pad – 900 x 400 x 4mm", "mouse"),
    ("Glorious GMMK Numpad Prebuilt – Wireless Macro Pad", "keyboard"),
    ("Apple AirPods 4 Wireless Earbuds, Bluetooth Headphones", "headset"),
])
def test_accessory_add_ons_are_rejected(title, category):
    assert parse_part(title, category) is None


@pytest.mark.parametrize("title, category", [
    ("Corsair K70 LUX Mechanical Gaming Keyboard Red LED CHERRY MX Red w/ Wrist Rest", "keyboard"),
    ("Fantech MH88 Wired (3.5mm) Gaming Headset, PC, PS, XBOX, including 3.5mm splitter adapter", "headset"),
    ('LG 32UN880 32" UHD 4K Ergo IPS Monitor, Ergonomic stand with C-clamp', "monitor"),
])
def test_accessory_extras_do_not_reject_the_product(title, category):
    assert parse_part(title, category) is not None


def test_cut_off_category_is_not_marked_complete(monkeypatch):
    """With more pages than the limit, products we did not reach must not be reported as gone."""
    from app.config import settings
    from app.scraping.igeek import PAGE_SIZE, IGeekScraper

    class Browser:
        pages_fetched = 0

        def fetch_json(self, url):
            return {"products": [{}] * PAGE_SIZE}

    monkeypatch.setattr("app.scraping.igeek.parse_products_json", lambda *a: [])
    monkeypatch.setattr(settings, "scraper_max_pages_per_category", 2)
    result = IGeekScraper().scrape(Browser(), only=["monitor"])
    assert "monitor" not in result.completed_categories


def test_oriental_sold_out_card_has_a_disabled_button_instead_of_a_label():
    card = """<article class="card"><h3 class="card-name"><a href="/{sku}" title="Card {sku}">Card</a></h3>
      <div class="card-foot"><div class="card-price"><span class="price"><small>JOD</small>549</span>
      {label}</div>{button}</div></article>"""
    html = card.format(sku=1, label='<span class="stock">In stock</span>',
                       button='<button type="button" class="btn-add" data-add="1"><span>Add</span></button>')
    html += card.format(sku=2, label='<span class="card-meta"></span>',
                        button='<button type="button" class="btn-add off" disabled><span>Out of stock</span></button>')
    items, _ = oriental.parse_category_page(html, "gpu", "https://os-jo.com")
    assert [(i.in_stock, i.price) for i in items] == [(True, 549), (False, 549)]
