"""Simple username + password login for MuleRadar (standard library only).

Login returns a temporary token (valid 8 hours). The browser sends it in the same
X-API-Key header as an API key, so the rest of main.py needs almost no change.
Permanent API keys keep working. One active session per user: a new login replaces the old one."""
import hashlib, hmac, os, secrets, sqlite3, time
from collections import defaultdict, deque
from typing import Optional
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

ITERATIONS = 600_000
SESSION_HOURS = 8
_fails = defaultdict(deque)
_dummy_hash = None


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${h.hex()}"


def check_password(password: str, stored: Optional[str]) -> bool:
    try:
        _, it, salt, h = (stored or "").split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _init(DB: str):
    """Adds the password and session columns to the existing users table."""
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, role TEXT, key_hash TEXT)")
    have = {r[1] for r in con.execute("PRAGMA table_info(users)")}
    for col, typ in (("pw_hash", "TEXT"), ("session_hash", "TEXT"), ("session_exp", "INTEGER")):
        if col not in have:
            con.execute(f"ALTER TABLE users ADD COLUMN {col} {typ}")
    con.commit(); con.close()


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangeIn(BaseModel):
    current_password: str = Field("", max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


def build_auth_router(DB: str, audit):
    _init(DB)
    router = APIRouter()

    @router.post("/auth/login")
    def login(request: Request, body: LoginIn):          # plain def: the slow hash runs in a worker thread
        global _dummy_hash
        ip, now = (request.client.host if request.client else "?"), time.time()
        buckets = [(ip, body.username.lower(), 5), (ip, "*", 30)]   # per user and per IP: failures in 10 minutes
        for b in buckets:
            q = _fails[b[:2]]
            while q and now - q[0] > 600:
                q.popleft()
            if len(q) >= b[2]:
                raise HTTPException(status_code=429, detail="Too many failed attempts. Wait 10 minutes and try again.")
        con = sqlite3.connect(DB)
        row = con.execute("SELECT username, role, pw_hash FROM users WHERE lower(username)=lower(?)",
                          (body.username,)).fetchone()
        if row is None and _dummy_hash is None:
            _dummy_hash = hash_password("not-a-real-password")
        ok = check_password(body.password, row[2] if row else _dummy_hash)   # same work for unknown users
        if not (row and ok):
            for b in buckets:
                _fails[b[:2]].append(now)
            con.close()
            raise HTTPException(status_code=401, detail="Wrong username or password.")
        _fails[buckets[0][:2]].clear()
        token = secrets.token_urlsafe(32)
        con.execute("UPDATE users SET session_hash=?, session_exp=? WHERE username=?",
                    (_sha(token), int(now + SESSION_HOURS * 3600), row[0]))
        con.commit(); con.close()
        audit(row[0], "LOGIN", "")
        return {"token": token, "username": row[0], "role": row[1], "expires_in": SESSION_HOURS * 3600}

    @router.post("/auth/logout")
    def logout(x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
        if x_api_key:
            con = sqlite3.connect(DB)
            con.execute("UPDATE users SET session_hash=NULL, session_exp=NULL WHERE session_hash=?", (_sha(x_api_key),))
            con.commit(); con.close()
        return {"ok": True}

    @router.post("/auth/change-password")
    def change_password(body: ChangeIn, x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
        if not x_api_key:
            raise HTTPException(status_code=401, detail="Sign in first.")
        h = _sha(x_api_key)
        con = sqlite3.connect(DB)
        row = con.execute("SELECT username, pw_hash FROM users WHERE key_hash=? OR (session_hash=? AND session_exp>?)",
                          (h, h, int(time.time()))).fetchone()
        if row is None:
            con.close()
            raise HTTPException(status_code=401, detail="Sign in again.")
        if row[1] and not check_password(body.current_password, row[1]):
            con.close()
            raise HTTPException(status_code=400, detail="Current password is wrong.")
        if body.new_password.lower() == row[0].lower():
            con.close()
            raise HTTPException(status_code=400, detail="Password must not be the same as the username.")
        con.execute("UPDATE users SET pw_hash=? WHERE username=?", (hash_password(body.new_password), row[0]))
        con.commit(); con.close()
        audit(row[0], "CHANGE_PASSWORD", "")
        return {"changed": True}

    return router