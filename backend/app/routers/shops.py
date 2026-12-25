"""Shops: every user can open one shop page; the items on it are the owner's marketplace listings."""
from __future__ import annotations

import math
import re
import unicodedata

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.constants import LISTING_CATEGORIES
from app.database import get_db
from app.models import Listing, Shop, User
from app.schemas import ShopCategoryOut, ShopIn, ShopOut, ShopPage, ShopSummaryOut, ShopUpdateIn
from app.security import get_current_user, get_optional_user
from app.services.uploads import delete_upload, save_image

router = APIRouter(prefix="/api/shops", tags=["shops"])
RESERVED_SLUGS = {"mine", "new", "edit"}  # these are pages of the site


def make_slug(db: Session, name: str, username: str) -> str:
    """'Omar's PC Corner' -> 'omars-pc-corner'. Arabic names have no Latin letters: use the username."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().replace("'", "")
    base = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:50].strip("-")
    if len(re.sub(r"[^a-z]", "", base)) < 2:
        base = re.sub(r"[^a-z0-9]+", "-", username.lower()).strip("-") or "shop"
    slug, n = base, 1
    while slug in RESERVED_SLUGS or db.scalar(select(Shop.id).where(Shop.slug == slug)):
        n += 1
        slug = f"{base}-{n}"
    return slug


def _load(db: Session, slug: str) -> Shop:
    shop = db.scalar(select(Shop).where(Shop.slug == slug.lower()).options(selectinload(Shop.owner))
                     .execution_options(populate_existing=True))
    if shop is None:
        raise HTTPException(404, "Shop not found")
    return shop


def _own(db: Session, slug: str, user: User) -> Shop:
    shop = _load(db, slug)
    if shop.owner_id != user.id and not user.is_admin:
        raise HTTPException(403, "This is not your shop")
    return shop


def _detail(db: Session, shop: Shop, viewer: User | None) -> ShopOut:
    out = ShopOut.model_validate(shop)
    out.has_phone = bool(shop.phone)
    if viewer is None:
        out.phone = None
    rows = db.execute(
        select(Listing.category, Listing.status, func.count()).where(Listing.shop_id == shop.id)
        .group_by(Listing.category, Listing.status)
    ).all()
    out.item_count = sum(n for _, state, n in rows if state == "active")
    out.sold_count = sum(n for _, state, n in rows if state == "sold")
    counts = {category: n for category, state, n in rows if state == "active"}
    out.categories = [ShopCategoryOut(slug=c, name=name, count=counts[c]) for c, name in LISTING_CATEGORIES.items() if c in counts]
    if viewer is not None and viewer.id == shop.owner_id:
        out.unlinked_count = db.scalar(
            select(func.count(Listing.id)).where(Listing.seller_id == viewer.id, Listing.shop_id.is_(None), Listing.status == "active")
        ) or 0
    return out


@router.get("", response_model=ShopPage)
def list_shops(
    q: str | None = Query(None, max_length=100),
    city: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=60),
    db: Session = Depends(get_db),
):
    """All shops, the ones with the most items first."""
    items = (
        select(Listing.shop_id, func.count().label("n")).where(Listing.status == "active", Listing.shop_id.is_not(None))
        .group_by(Listing.shop_id).subquery()
    )
    count = func.coalesce(items.c.n, 0)
    stmt = select(Shop, count).outerjoin(items, items.c.shop_id == Shop.id)
    for token in (q or "").lower().split()[:8]:
        like = f"%{token}%"
        stmt = stmt.where(or_(func.lower(Shop.name).like(like), func.lower(func.coalesce(Shop.description, "")).like(like)))
    if city:
        stmt = stmt.where(Shop.city == city)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.options(selectinload(Shop.owner)).order_by(count.desc(), Shop.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    out = []
    for shop, n in rows:
        summary = ShopSummaryOut.model_validate(shop)
        summary.item_count = n
        out.append(summary)
    return ShopPage(items=out, total=total, page=page, page_size=page_size, pages=max(1, math.ceil(total / page_size)))


@router.post("", response_model=ShopOut, status_code=status.HTTP_201_CREATED)
def create_shop(body: ShopIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.shop is not None:
        raise HTTPException(409, "You already have a shop")
    data = body.model_dump(exclude={"add_existing_listings"})
    shop = Shop(owner_id=user.id, slug=make_slug(db, body.name, user.username), **{k: v or None for k, v in data.items()})
    shop.city = shop.city or user.city
    db.add(shop)
    try:
        db.flush()
    except IntegrityError as exc:  # two requests at the same moment
        db.rollback()
        raise HTTPException(409, "You already have a shop, or the name was just taken - please try again") from exc
    if body.add_existing_listings:
        db.execute(update(Listing).where(Listing.seller_id == user.id).values(shop_id=shop.id))
    db.commit()
    return _detail(db, _load(db, shop.slug), user)


@router.get("/{slug}", response_model=ShopOut)
def get_shop(slug: str, db: Session = Depends(get_db), viewer: User | None = Depends(get_optional_user)):
    return _detail(db, _load(db, slug), viewer)


@router.patch("/{slug}", response_model=ShopOut)
def update_shop(slug: str, body: ShopUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    shop = _own(db, slug, user)
    for key, value in body.model_dump(exclude_unset=True).items():
        if key == "name" and not value:
            continue
        setattr(shop, key, value or None)
    db.commit()
    return _detail(db, _load(db, slug), user)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shop(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Removes the shop page. Its items stay online as the owner's personal listings."""
    shop = _own(db, slug, user)
    logo, cover = shop.logo_url, shop.cover_url
    db.delete(shop)
    db.commit()
    delete_upload(logo)
    delete_upload(cover)


@router.post("/{slug}/add-listings", response_model=ShopOut)
def add_all_listings(slug: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Put all the owner's listings that are not in the shop yet into it."""
    shop = _own(db, slug, user)
    db.execute(update(Listing).where(Listing.seller_id == shop.owner_id, Listing.shop_id.is_(None)).values(shop_id=shop.id))
    db.commit()
    return _detail(db, _load(db, slug), user)


@router.post("/{slug}/{kind}", response_model=ShopOut)
def upload_shop_image(
    slug: str, kind: str, file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """kind = logo or cover"""
    if kind not in ("logo", "cover"):
        raise HTTPException(404, "Not found")
    shop = _own(db, slug, user)
    url = save_image(file, f"shops/{shop.id}", max_side=400 if kind == "logo" else 1600)
    old = getattr(shop, f"{kind}_url")
    setattr(shop, f"{kind}_url", url)
    db.commit()
    delete_upload(old)
    return _detail(db, _load(db, slug), user)
