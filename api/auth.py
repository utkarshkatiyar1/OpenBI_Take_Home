"""Authentication. Users come from users.json (via gold.dim_user). Demo credential: shared password from env.

Token carries ONLY the user id. Role and scope are re-read from the database on every request (metrics/scope.py),
so a tampered/stale role claim can never widen access.
"""
import hashlib
import hmac
import os
import time

import jwt
from fastapi import Depends, Header, HTTPException

ALGO = "HS256"
TTL_SECONDS = 3600


def _secret():
    s = os.environ.get("JWT_SECRET")
    if not s or len(s) < 32:
        raise RuntimeError("JWT_SECRET env var (>=32 chars) is required")
    return s


def _demo_password():
    p = os.environ.get("DEMO_PASSWORD")
    if not p:
        raise RuntimeError("DEMO_PASSWORD env var is required")
    return p


def check_password(supplied: str) -> bool:
    return hmac.compare_digest(
        hashlib.sha256(supplied.encode()).digest(), hashlib.sha256(_demo_password().encode()).digest())


def issue_token(user_id: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": user_id, "iat": now, "exp": now + TTL_SECONDS}, _secret(), algorithm=ALGO)


def current_user_id(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "missing bearer token")
    try:
        claims = jwt.decode(authorization[7:], _secret(), algorithms=[ALGO], options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid or expired token")
    return claims["sub"]


UserId = Depends(current_user_id)
