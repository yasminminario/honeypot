from hashlib import pbkdf2_hmac
from hmac import compare_digest
import os

from fastapi import HTTPException, Request
from itsdangerous import BadData, URLSafeTimedSerializer

from .config import COOKIE, SESSION_LIFETIME, setting


def require_origin(request: Request):
    origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8000")
    origin = request.headers.get("origin")
    expected = f"{request.url.scheme}://{request.headers.get('host')}"
    if origin != expected or origin not in origins.split(","):
        raise HTTPException(403, "Origin rejected")


def signer():
    return URLSafeTimedSerializer(setting("SESSION_SIGNING_KEY"), salt="cyberbee-operator")


def check_credentials(username, password):
    salt, expected = setting("DEMO_PASSWORD_HASH").split(":")
    digest = pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    password_matches = compare_digest(digest, bytes.fromhex(expected))
    return password_matches and compare_digest(username.encode(), setting("DEMO_USERNAME").encode())


def operator(request: Request):
    try:
        username = signer().loads(request.cookies.get(COOKIE, ""), max_age=SESSION_LIFETIME)
        if username == setting("DEMO_USERNAME"):
            return username
    except BadData:
        pass
    raise HTTPException(401, "Authentication required")
