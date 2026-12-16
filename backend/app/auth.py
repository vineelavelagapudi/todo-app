import os
import time

import jwt
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User

SECRET = os.getenv("SECRET_KEY", "dev-secret-change-me-dev-secret-change-me")
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
DEV_LOGIN = os.getenv("DEV_LOGIN", "false").lower() == "true"

router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
if GOOGLE_CLIENT_ID:
    oauth.register(
        name="google",
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        client_kwargs={"scope": "openid email profile"},
    )


def make_token(uid: int, ttl: int = 86400) -> str:
    return jwt.encode({"uid": uid, "exp": int(time.time()) + ttl}, SECRET, algorithm="HS256")


def _get_or_create_user(db: Session, sub: str, email: str, name: str | None) -> User:
    user = db.scalar(select(User).where(User.sub == sub))
    if not user:
        user = User(sub=sub, email=email, name=name)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@router.get("/config")
def config():
    """Tells the UI which login options are available."""
    return {"google": bool(GOOGLE_CLIENT_ID), "dev_login": DEV_LOGIN}


@router.get("/login")
async def login(request: Request):
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(503, "Google OIDC is not configured (set GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET)")
    return await oauth.google.authorize_redirect(request, f"{PUBLIC_URL}/api/auth/callback")


@router.get("/callback")
async def callback(request: Request, db: Session = Depends(get_db)):
    token = await oauth.google.authorize_access_token(request)
    info = token["userinfo"]
    user = _get_or_create_user(db, info["sub"], info["email"], info.get("name"))
    request.session["user_id"] = user.id
    return RedirectResponse("/")


@router.get("/dev-login")
def dev_login(request: Request, db: Session = Depends(get_db)):
    """Local-only shortcut so you can run everything without Google credentials."""
    if not DEV_LOGIN:
        raise HTTPException(404, "Not found")
    user = _get_or_create_user(db, "dev-user", "dev@example.com", "Dev User")
    request.session["user_id"] = user.id
    return RedirectResponse("/")


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid = request.session.get("user_id")
    auth = request.headers.get("authorization", "")
    if not uid and auth.startswith("Bearer "):  # agent / MCP / Postman path
        try:
            uid = jwt.decode(auth[7:], SECRET, algorithms=["HS256"])["uid"]
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, uid) if uid else None
    if not user:
        raise HTTPException(401, "Not authenticated")
    return user


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name}


@router.post("/token")
def token(user: User = Depends(current_user)):
    """24h bearer token for Postman, scripts and the MCP server."""
    return {"token": make_token(user.id)}
