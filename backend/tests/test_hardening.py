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


def _register(client, name):
    body = {"email": f"{name}@example.com", "username": name, "password": "correct-horse-9"}
    assert client.post("/api/auth/register", json=body).status_code == 201


def _login(client, login, password="wrong"):
    return client.post("/api/auth/login", json={"login": login, "password": password}).status_code


def test_wrong_passwords_lock_the_account_for_a_while(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures", 3)
    monkeypatch.setattr(settings, "login_max_failures_per_address", 6)
    _register(client, "victim")
    _register(client, "other")
    # e-mail and username count towards the same three
    assert [_login(client, n) for n in ("victim", "victim@example.com", "VICTIM")] == [401, 401, 401]
    assert _login(client, "victim") == 429
    assert _login(client, "victim@example.com", "correct-horse-9") == 429  # no way to tell it was right
    form = {"username": "victim", "password": "correct-horse-9"}
    assert client.post("/api/auth/token", data=form).status_code == 429
    # the refused attempts did not use up the address's allowance
    for _ in range(5):
        assert _login(client, "victim") == 429
    assert _login(client, "other", "correct-horse-9") == 200


def test_one_address_cannot_try_many_accounts(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures_per_address", 4)
    _register(client, "member")
    assert [_login(client, f"guess{i}") for i in range(4)] == [401] * 4
    assert _login(client, "guess4") == 429
    assert _login(client, "member", "correct-horse-9") == 429


def test_correct_passwords_are_not_counted(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures", 3)
    monkeypatch.setattr(settings, "login_max_failures_per_address", 4)
    _register(client, "regular")
    assert [_login(client, "regular", "correct-horse-9") for _ in range(8)] == [200] * 8
    # a success also starts the account's count again
    assert [_login(client, "regular") for _ in range(2)] == [401, 401]
    assert _login(client, "regular", "correct-horse-9") == 200
    assert [_login(client, "regular") for _ in range(2)] == [401, 401]


def test_unknown_names_are_limited_like_real_ones(client, monkeypatch):
    monkeypatch.setattr(settings, "login_max_failures", 3)
    assert [_login(client, "nobody") for _ in range(4)] == [401, 401, 401, 429]
