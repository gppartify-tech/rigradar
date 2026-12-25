"""Fixed vocabularies shared by the API, scrapers and frontend."""

# Parts that go INSIDE a PC. The builder, the recommender and the compatibility checks only
# know these. Order = order shown in the UI and in a build.
PART_CATEGORIES: dict[str, dict[str, str]] = {
    "cpu": {"name": "Processors", "singular": "CPU"},
    "gpu": {"name": "Graphics Cards", "singular": "Graphics card"},
    "motherboard": {"name": "Motherboards", "singular": "Motherboard"},
    "ram": {"name": "Memory (RAM)", "singular": "Memory kit"},
    "storage": {"name": "Storage", "singular": "Storage drive"},
    "psu": {"name": "Power Supplies", "singular": "Power supply"},
    "case": {"name": "Cases", "singular": "Case"},
    "cooler": {"name": "CPU Coolers", "singular": "CPU cooler"},
}
PART_SLUGS = tuple(PART_CATEGORIES)

# Accessories: searched, compared and tracked like parts, but never part of a "build".
ACCESSORY_CATEGORIES: dict[str, dict[str, str]] = {
    "monitor": {"name": "Monitors", "singular": "Monitor"},
    "mouse": {"name": "Mice", "singular": "Mouse"},
    "keyboard": {"name": "Keyboards", "singular": "Keyboard"},
    "headset": {"name": "Headsets", "singular": "Headset"},
}
ACCESSORY_SLUGS = tuple(ACCESSORY_CATEGORIES)

# Everything in the price-comparison catalog.
CATEGORIES: dict[str, dict[str, str]] = {**PART_CATEGORIES, **ACCESSORY_CATEGORIES}
CATEGORY_SLUGS = tuple(CATEGORIES)

# Marketplace item condition.
CONDITIONS: dict[str, str] = {
    "new": "New (sealed)",
    "like_new": "Like new",
    "good": "Used - good",
    "fair": "Used - fair",
    "for_parts": "For parts / not working",
}

LISTING_STATUSES = ("active", "sold", "hidden")

JORDAN_CITIES = (
    "Amman", "Zarqa", "Irbid", "Aqaba", "Salt", "Madaba", "Jerash",
    "Mafraq", "Karak", "Ajloun", "Ma'an", "Tafilah",
)

# Marketplace listings may also be for whole PCs, laptops and other gear.
LISTING_CATEGORIES: dict[str, str] = {
    **{slug: meta["name"] for slug, meta in CATEGORIES.items()},
    "pc": "Complete PCs",
    "laptop": "Laptops",
    "peripheral": "Other peripherals",
    "other": "Other",
}

NOTIFICATION_KINDS = ("target_reached", "price_drop", "back_in_stock", "system")
