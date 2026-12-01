import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer

from database import DATA, Session, User

key_file = DATA / "jwt.key"
if not key_file.exists():
    try:
        with key_file.open("x", encoding="ascii") as file:
            file.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
KEY = key_file.read_text(encoding="ascii")
COOKIE = "dariqai_session"
oauth = OAuth2PasswordBearer(tokenUrl="/api/token", auto_error=False)


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def verify_password(password, stored):
    return hmac.compare_digest(hash_password(password, stored.split(":")[0]), stored)


def token_for(user):
    expiry = datetime.now(timezone.utc) + timedelta(hours=8)
    return jwt.encode({"sub": str(user.id), "exp": expiry}, KEY, algorithm="HS256")


def get_db():
    with Session() as db:
        yield db


def signed_in(request: Request, bearer=Depends(oauth), db=Depends(get_db)):
    token = bearer or request.cookies.get(COOKIE)
    if token:
        try:
            claims = jwt.decode(token, KEY, algorithms=["HS256"], options={"require": ["sub", "exp"]})
            return db.get(User, int(claims["sub"]))
        except (jwt.InvalidTokenError, ValueError):
            pass
    return None


def require_user(user=Depends(signed_in)):
    if user is None:
        raise HTTPException(401, "Алдымен жүйеге кіріңіз.", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user=Depends(require_user)):
    if user.role != "admin":
        raise HTTPException(403, "Әкімші рөлі қажет.")
    return user
