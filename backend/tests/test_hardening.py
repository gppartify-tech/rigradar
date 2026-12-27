import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.config import PUBLIC_ADMIN_PASSWORD, PUBLIC_SECRET_KEYS, Settings, settings
from app.models import User
from app.security import verify_password
from app.schemas import ListingIn
from app.seed import create_admin, secure_admin


def test_public_secret_key_is_replaced():
    for value in PUBLIC_SECRET_KEYS:
        assert Settings(secret_key=value).secret_key not in PUBLIC_SECRET_KEYS


def test_admin_never_keeps_the_public_password(db, monkeypatch):
    create_admin(db, "boss@example.com", PUBLIC_ADMIN_PASSWORD, "boss")
    monkeypatch.setattr(settings, "admin_email", "boss@example.com")
    monkeypatch.setattr(settings, "admin_password", PUBLIC_ADMIN_PASSWORD)
    secure_admin(db)
    admin = db.scalar(select(User).where(User.username == "boss"))
    assert not verify_password(PUBLIC_ADMIN_PASSWORD, admin.password_hash)


def test_odd_input_is_not_a_server_error(client):
    huge = "9" * 20
    assert client.get(f"/api/products?page={huge}").status_code == 422
    assert client.get(f"/api/products/{huge}").status_code == 422
    assert client.get("/api/products?q=%00").status_code == 422
    assert client.get("/api/products/abc").status_code == 404


def test_listing_title_of_spaces_is_rejected():
    with pytest.raises(ValidationError):
        ListingIn(title=" " * 8, category="gpu", condition="good", price=10)
