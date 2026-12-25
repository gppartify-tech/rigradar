"""What the assistant can DO: search parts, plan a build, check compatibility, look at the marketplace.

The AI mode offers these functions to Claude as "tools" (TOOLS describes them to the model), and the
offline mode calls the same functions directly. Everything they return comes from our database.
"""
from __future__ import annotations

import json
import logging
import re
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.constants import CATEGORY_SLUGS, LISTING_CATEGORIES, PART_SLUGS
from app.models import Listing, Offer, Product, Shop
from app.schemas import ChatOut, ProductSummaryOut, RecommendIn, RecommendOut
from app.services.catalog import apply_sort, build_product_query, with_store
from app.services.compatibility import build_report
from app.services.recommender import recommend

log = logging.getLogger(__name__)
PRODUCT_REF = re.compile(r"\[\[product:(\d+)\]\]")

_CATEGORY_ENUM = list(CATEGORY_SLUGS)
TOOLS = [
    {
        "name": "search_parts",
        "description": (
            "Search the live catalog of PC parts and accessories (monitors, mice, keyboards, headsets) sold by the "
            "three Jordanian stores, with the current lowest price in JOD, the store, stock status and key specs. "
            "Call this whenever the user asks about specific products, prices, availability, cheaper or faster "
            "alternatives, or wants options in a category."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": _CATEGORY_ENUM, "description": "Product category."},
                "query": {"type": "string", "description": "Free text such as 'rtx 4060', 'ryzen 5' or 'ddr5 32gb'. Empty to browse."},
                "max_price": {"type": "number", "description": "Maximum price in JOD."},
                "min_price": {"type": "number", "description": "Minimum price in JOD."},
                "sort": {"type": "string", "enum": ["price_asc", "price_desc", "performance"],
                         "description": "performance = fastest first (CPUs/GPUs), highest refresh rate first (monitors)."},
                "in_stock_only": {"type": "boolean", "description": "Default true."},
                "limit": {"type": "integer", "description": "1-10, default 6."},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "recommend_build",
        "description": (
            "Build a complete, compatible PC from in-stock parts for a budget, using Partify's recommender "
            "(budget split by use case, socket/RAM/PSU/case compatibility checks). Call this when the user wants "
            "a full build or asks what they can get for a budget. Returns the parts, prices, total and notes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "budget": {"type": "number", "description": "Total budget in JOD (150-20000)."},
                "use_case": {"type": "string", "enum": ["gaming", "streaming", "creator", "office", "workstation"],
                             "description": "creator = video editing/3D/design, workstation = AI/CAD/heavy multi-core."},
                "resolution": {"type": "string", "enum": ["1080p", "1440p", "4k"], "description": "Gaming resolution, if known."},
                "cpu_brand": {"type": "string", "enum": ["any", "amd", "intel"]},
                "gpu_brand": {"type": "string", "enum": ["any", "nvidia", "amd", "intel"]},
                "owned": {"type": "array", "items": {"type": "string", "enum": list(PART_SLUGS)},
                          "description": "Parts the user already has: they are not bought again."},
                "gpu_model": {"type": "string", "description": "Only when the user insists on a card, e.g. 'RTX 5070'."},
                "cpu_model": {"type": "string", "description": "Only when the user insists on a processor, e.g. 'Ryzen 5 7600'."},
            },
            "required": ["budget", "use_case"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "check_compatibility",
        "description": "Check whether specific catalog parts work together (socket, RAM type, case size, PSU wattage, graphics output).",
        "input_schema": {
            "type": "object",
            "properties": {"product_ids": {"type": "array", "items": {"type": "integer"}, "description": "Catalog product ids."}},
            "required": ["product_ids"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "get_product",
        "description": "Get full specs and every store's current price and stock for one catalog product.",
        "input_schema": {
            "type": "object",
            "properties": {"product_id": {"type": "integer"}},
            "required": ["product_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "search_marketplace",
        "description": (
            "Search items (mostly used) that users of this site are selling, some through their own shop. "
            "Call when the user asks for used parts or has a very tight budget."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string", "enum": list(LISTING_CATEGORIES)},
                "max_price": {"type": "number"},
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "list_shops",
        "description": "List the shops that users of this site have opened, with city and number of items. Not the three big stores.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Words in the shop name or description. Empty for all."}},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


# --------------------------------------------------------------------------- tool implementations
class ToolState:
    """Remembers products/builds returned by tools so the API can send them to the frontend."""

    def __init__(self):
        self.products: dict[int, Product] = {}
        self.build: RecommendOut | None = None

    def remember(self, products):
        for p in products:
            self.products[p.id] = p


def _compact(p: Product) -> dict:
    keep = ("socket", "cores", "chip", "vram_gb", "score", "gaming_score", "multi_score", "chipset", "memory_type",
            "form_factor", "wifi", "capacity_gb", "speed_mhz", "storage_type", "wattage", "efficiency",
            "cooler_type", "radiator_mm", "igpu", "tdp_w", "size_in", "resolution", "refresh_hz", "panel",
            "connection", "dpi", "switch_type", "layout", "noise_cancelling")
    return {
        "id": p.id, "name": p.name, "category": p.category,
        "price_jod": float(p.best_price) if p.best_price is not None else None,
        "store": p.best_store.name if p.best_store else None,
        "in_stock": p.in_stock, "stores_selling": p.offer_count,
        "specs": {k: v for k, v in (p.specs or {}).items() if k in keep},
    }


def tool_search_parts(db: Session, state: ToolState, args: dict) -> dict:
    category = args.get("category")
    if category not in CATEGORY_SLUGS:
        category = None
    query = (args.get("query") or "").strip() or None
    if not category and not query:
        return {"error": "Give a category or a search query."}
    limit = min(max(int(args.get("limit") or 6), 1), 10)
    stmt = build_product_query(
        category=category, q=query, min_price=args.get("min_price"), max_price=args.get("max_price"),
        in_stock=args.get("in_stock_only", True),
    )
    rows = db.scalars(with_store(apply_sort(stmt, args.get("sort") or "price_asc", category)).limit(limit)).all()
    state.remember(rows)
    return {"results": [_compact(p) for p in rows], "count": len(rows)}


def tool_recommend_build(db: Session, state: ToolState, args: dict) -> dict:
    budget = min(max(float(args.get("budget") or 0), 150), 20000)
    req = RecommendIn(
        budget=Decimal(str(budget)), use_case=args.get("use_case") or "gaming", resolution=args.get("resolution"),
        cpu_brand=args.get("cpu_brand") or "any", gpu_brand=args.get("gpu_brand") or "any",
        owned=[c for c in args.get("owned") or [] if c in PART_SLUGS],
        gpu_model=args.get("gpu_model") or None, cpu_model=args.get("cpu_model") or None,
    )
    rec = recommend(db, req)
    state.build = rec
    ids = [part.product.id for part in rec.parts]
    state.remember(db.scalars(select(Product).where(Product.id.in_(ids)).options(selectinload(Product.best_store))).all())
    return {
        "parts": [{"category": p.category, "id": p.product.id, "name": p.product.name, "price_jod": p.price,
                   "store": p.product.best_store.name if p.product.best_store else None, "why": p.reason}
                  for p in rec.parts],
        "total_jod": rec.total_price, "budget_jod": rec.budget, "leftover_jod": rec.leftover,
        "estimated_watts": rec.estimated_wattage, "compatible": rec.compatible,
        "issues": [i.message for i in rec.issues if i.level != "info"], "notes": rec.notes,
    }


def tool_check_compatibility(db: Session, state: ToolState, args: dict) -> dict:
    ids = [int(i) for i in (args.get("product_ids") or [])][:12]
    products = db.scalars(select(Product).where(Product.id.in_(ids)).options(selectinload(Product.best_store))).all()
    if not products:
        return {"error": "None of those product ids exist."}
    state.remember(products)
    parts = {p.category: p for p in products}
    report = build_report(parts)
    return {"compatible": report.compatible, "total_jod": report.total_price, "estimated_watts": report.estimated_wattage,
            "recommended_psu_watts": report.recommended_psu_w,
            "issues": [{"level": i.level, "message": i.message} for i in report.issues]}


def tool_get_product(db: Session, state: ToolState, args: dict) -> dict:
    product = db.scalar(select(Product).where(Product.id == int(args.get("product_id") or 0))
                        .options(selectinload(Product.offers).selectinload(Offer.store), selectinload(Product.best_store)))
    if product is None:
        return {"error": "Product not found."}
    state.remember([product])
    data = _compact(product)
    data["specs"] = {k: v for k, v in (product.specs or {}).items() if not k.startswith("_")}
    data["offers"] = [{"store": o.store.name, "price_jod": float(o.price) if o.price else None,
                       "in_stock": o.in_stock, "url": o.url} for o in product.offers if o.is_active]
    return data


def tool_search_marketplace(db: Session, state: ToolState, args: dict) -> dict:
    stmt = select(Listing).where(Listing.status == "active").options(selectinload(Listing.seller), selectinload(Listing.shop))
    if q := (args.get("query") or "").strip():
        for token in q.lower().split()[:6]:
            stmt = stmt.where(or_(func.lower(Listing.title).like(f"%{token}%"), func.lower(Listing.description).like(f"%{token}%")))
    if args.get("category") in LISTING_CATEGORIES:
        stmt = stmt.where(Listing.category == args["category"])
    if args.get("max_price"):
        stmt = stmt.where(Listing.price <= args["max_price"])
    rows = db.scalars(stmt.order_by(Listing.created_at.desc()).limit(8)).all()
    return {"listings": [{"title": r.title, "price_jod": float(r.price), "condition": r.condition, "city": r.city,
                          "seller": r.seller.username, "shop": r.shop.name if r.shop else None,
                          "link": f"/marketplace/{r.id}"} for r in rows]}


def tool_list_shops(db: Session, state: ToolState, args: dict) -> dict:
    items = func.count(Listing.id)
    stmt = (select(Shop, items).outerjoin(Listing, (Listing.shop_id == Shop.id) & (Listing.status == "active"))
            .group_by(Shop.id).order_by(items.desc(), Shop.id).limit(8))
    for token in (args.get("query") or "").lower().split()[:6]:
        like = f"%{token}%"
        stmt = stmt.where(or_(func.lower(Shop.name).like(like), func.lower(func.coalesce(Shop.description, "")).like(like)))
    return {"shops": [{"name": shop.name, "city": shop.city, "items_for_sale": n, "link": f"/shops/{shop.slug}"}
                      for shop, n in db.execute(stmt).all()]}


TOOL_HANDLERS = {
    "search_parts": tool_search_parts,
    "recommend_build": tool_recommend_build,
    "check_compatibility": tool_check_compatibility,
    "get_product": tool_get_product,
    "search_marketplace": tool_search_marketplace,
    "list_shops": tool_list_shops,
}


def run_tool(db: Session, state: ToolState, name: str, args: dict) -> tuple[str, bool]:
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return json.dumps({"error": f"Unknown tool {name}"}), True
    try:
        result = handler(db, state, args if isinstance(args, dict) else {})
        return json.dumps(result, ensure_ascii=False, default=str), "error" in result
    except Exception as exc:  # noqa: BLE001 - report tool failures back to the model
        log.exception("tool %s failed", name)
        return json.dumps({"error": f"{type(exc).__name__}: {exc}"}), True


# --------------------------------------------------------------------------- reply
def finish(text: str, state: ToolState, mode: str = "ai") -> ChatOut:
    referenced = [int(i) for i in PRODUCT_REF.findall(text)]
    products = [state.products[i] for i in dict.fromkeys(referenced) if i in state.products]
    return ChatOut(reply=text.strip(), mode=mode,
                   products=[ProductSummaryOut.model_validate(p) for p in products], build=state.build)
