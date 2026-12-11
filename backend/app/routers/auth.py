from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from ..db import DB, get_db
from ..security import RateLimit, current_user, hash_password, make_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
_limit = RateLimit(10, 300)


class Login(BaseModel):
    email: EmailStr
    password: str


class Pw(BaseModel):
    current: str
    new: str


@router.post("/login", dependencies=[Depends(_limit)])
def login(body: Login, db: DB = Depends(get_db)):
    u = db.one("SELECT id, email, name, password_hash FROM admin_users WHERE email=%s", (body.email.lower(),))
    if not u or not verify_password(body.password, u["password_hash"]):
        raise HTTPException(401, "Incorrect email or password")
    return {"token": make_token(u), "user": {"id": u["id"], "email": u["email"], "name": u["name"]}}


def _public(u: dict) -> dict:
    return {"id": u["id"], "email": u["email"], "name": u["name"], "first_name": u.get("first_name", ""), "last_name": u.get("last_name", "")}


@router.get("/me")
def me(u: dict = Depends(current_user)):
    return _public(u)


class Profile(BaseModel):
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    email: EmailStr


@router.put("/profile")
def update_profile(body: Profile, u: dict = Depends(current_user), db: DB = Depends(get_db)):
    first, last, email = body.first_name.strip(), body.last_name.strip(), body.email.lower()
    if not first:
        raise HTTPException(400, "First name is required")
    if db.val("SELECT id FROM admin_users WHERE email=%s AND id<>%s", (email, u["id"])):
        raise HTTPException(409, "That email address is already used by another account")
    full = f"{first} {last}".strip()
    db.run("UPDATE admin_users SET first_name=%s, last_name=%s, name=%s, email=%s WHERE id=%s", (first, last, full, email, u["id"]))
    db.commit()
    return _public({"id": u["id"], "email": email, "name": full, "first_name": first, "last_name": last})


@router.post("/password")
def change_password(body: Pw, u: dict = Depends(current_user), db: DB = Depends(get_db)):
    cur = db.val("SELECT password_hash FROM admin_users WHERE id=%s", (u["id"],))
    if not verify_password(body.current, cur):
        raise HTTPException(400, "Current password is incorrect")
    if len(body.new) < 10:
        raise HTTPException(400, "New password must be at least 10 characters")
    if body.new == body.current:
        raise HTTPException(400, "The new password must be different from the current one")
    db.run("UPDATE admin_users SET password_hash=%s WHERE id=%s", (hash_password(body.new), u["id"]))
    db.commit()
    return {"ok": True}
