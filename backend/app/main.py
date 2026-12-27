"""FastAPI application entry point.

Run locally:   uvicorn app.main:app --reload
API docs:      http://localhost:8000/docs
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import DataError

from app.config import settings
from app.database import engine
from app.routers import admin, auth, builds, catalog, chat, marketplace, notifications, shops, users, wishlist
from app.services.uploads import upload_root

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description=(
        "Price comparison for PC parts and accessories in Jordan (iGeek, CompuJordan, Oriental Store), "
        "price-drop alerts, an AI build assistant, a marketplace and user shops."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DataError)
def database_rejected_value(request: Request, exc: DataError):
    """A number too large or a NUL character: the caller's mistake, not a server crash."""
    return JSONResponse({"detail": "Invalid input"}, status_code=422)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # A mistyped address such as /api/products/abc is simply a page that doesn't exist.
    if any(error["loc"][0] == "path" for error in exc.errors()):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return await request_validation_exception_handler(request, exc)


for module in (auth, users, catalog, wishlist, notifications, marketplace, shops, builds, chat, admin):
    app.include_router(module.router)

# User uploads (marketplace photos, avatars). In production nginx can serve this folder directly.
app.mount("/uploads", StaticFiles(directory=upload_root()), name="uploads")


@app.get("/api/health", tags=["meta"])
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
