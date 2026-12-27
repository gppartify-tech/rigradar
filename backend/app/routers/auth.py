"""Registration and login (JWT bearer tokens)."""
import hashlib

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import LoginIn, MeOut, RegisterIn, TokenOut
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services import ratelimit

router = APIRouter(prefix="/api/auth", tags=["auth"])

LOGIN_WINDOW_SECONDS = 15 * 60
TOO_MANY_LOGINS = "Too many wrong passwords - please wait 15 minutes and try again."


def _token_for(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user=MeOut.model_validate(user))


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    clash = db.scalar(
        select(User).where(or_(User.email == email, func.lower(User.username) == body.username.lower()))
    )
    if clash:
        field = "email" if clash.email == email else "username"
        raise HTTPException(status.HTTP_409_CONFLICT, f"This {field} is already registered")
    user = User(
        email=email,
        username=body.username,
        display_name=body.display_name or body.username,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _token_for(user)


def _authenticate(db: Session, request: Request, login: str, password: str) -> User:
    """Check a password, allowing only a few wrong ones per account and per network address.

    Every attempt is counted *before* the password is looked at, so parallel requests cannot slip
    past the limit; a correct password then takes its attempt back.
    """
    login = login.strip().lower()
    address = request.client.host if request.client else "unknown"
    address_key = ratelimit.hit(f"login:address:{address}", settings.login_max_failures_per_address,
                                LOGIN_WINDOW_SECONDS, TOO_MANY_LOGINS)
    user = db.scalar(select(User).where(or_(User.email == login, func.lower(User.username) == login)))
    # By user id, so that e-mail and username share one count. Unknown names are limited too, so
    # the answer does not reveal whether an account exists.
    account = f"user:{user.id}" if user else "name:" + hashlib.sha256(login.encode()).hexdigest()
    try:
        account_key = ratelimit.hit(f"login:{account}", settings.login_max_failures,
                                    LOGIN_WINDOW_SECONDS, TOO_MANY_LOGINS)
    except HTTPException:
        ratelimit.take_back(address_key)  # refused without checking a password
        raise
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong e-mail/username or password")
    ratelimit.clear(account_key)
    ratelimit.take_back(address_key)
    return user


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    return _token_for(_authenticate(db, request, body.login, body.password))


@router.post("/token", include_in_schema=True, summary="OAuth2 form login (used by the /docs Authorize button)")
def token(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _authenticate(db, request, form.username, form.password)
    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return user
