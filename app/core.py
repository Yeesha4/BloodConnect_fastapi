import hashlib, hmac, os, re, secrets
from datetime import date, datetime, timedelta
from pathlib import Path
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from .db import get_db
from .models import User, UserSession

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=BASE / "templates")
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
GAP_DAYS = int(os.getenv("DONATION_GAP_DAYS", "90"))
HOURS = int(os.getenv("SESSION_HOURS", "8"))

# ----- passwords: we save only a scrambled form -----
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1)
    return f"{salt}${digest.hex()}"

def check_password(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)

# ----- login sessions, saved in the database -----
def _hash(token): return hashlib.sha256(token.encode()).hexdigest()

def new_session(request, db, user_id=None):
    old = getattr(request.state, "session", None)
    if old:
        db.delete(old)
    token = secrets.token_urlsafe(32)
    s = UserSession(token_hash=_hash(token), user_id=user_id, csrf_token=secrets.token_hex(32),
                    expires_at=datetime.now() + timedelta(hours=HOURS))
    db.add(s); db.commit()
    request.state.session, request.state.cookie = s, token
    return s

def load_session(request: Request, db=Depends(get_db)):
    token = request.cookies.get("sid")
    s = db.get(UserSession, _hash(token)) if token else None
    if s and s.expires_at < datetime.now():       # session expired
        db.delete(s); db.commit(); s = None
    request.state.session = s
    s = s or new_session(request, db)
    request.state.user = s.user if s.user and s.user.is_active else None

async def form_data(request: Request):            # what the user typed
    return await request.form()

async def csrf_protect(request: Request, _=Depends(load_session)):
    # CSRF check: the form must come from our own website
    if request.method == "POST":
        sent = str((await request.form()).get("csrf_token", ""))
        if not hmac.compare_digest(sent.encode(), request.state.session.csrf_token.encode()):
            raise HTTPException(403, "This form expired. Reload the page and try again.")

def require(*roles):                              # allow only these roles
    def dependency(request: Request) -> User:
        user = request.state.user
        if not user:
            raise HTTPException(401)
        if roles and user.role not in roles:
            raise HTTPException(403, "Your account cannot open this page.")
        return user
    return dependency

def render(request, name, status_code=200, **ctx):    # show an HTML page
    ctx.update(user=request.state.user, csrf=request.state.session.csrf_token,
               groups=BLOOD_GROUPS, today=date.today())
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)

def redirect(url): return RedirectResponse(url, status_code=303)

# ----- checking form values -----
def text(f, name, limit=120, required=True):
    value = str(f.get(name, "")).strip()
    if required and not value:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} is required.")
    if len(value) > limit:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} is too long.")
    return value

def number(f, name, low, high):
    value = text(f, name)
    if not value.isdecimal() or not low <= int(value) <= high:
        raise ValueError(f"{name.replace('_', ' ').capitalize()} must be between {low} and {high}.")
    return int(value)

def group(f):
    value = text(f, "blood_group")
    if value not in BLOOD_GROUPS:
        raise ValueError("Choose a valid blood group.")
    return value

def location(f):
    data = {"city": text(f, "city", 60), "locality": text(f, "locality", 60), "pin_code": text(f, "pin_code")}
    if not re.fullmatch(r"\d{6}", data["pin_code"]):
        raise ValueError("PIN code must be 6 digits.")
    return data

def contact(f):
    data = {"full_name": text(f, "full_name", 100), "phone": text(f, "phone")}
    if not re.fullmatch(r"\+?\d{10,13}", data["phone"]):
        raise ValueError("Enter a valid phone number.")
    return data

def donor_fields(f):
    last = text(f, "last_donation_date", required=False)
    last = date.fromisoformat(last) if last else None
    if last and last > date.today():
        raise ValueError("Last donation date cannot be in the future.")
    return {"blood_group": group(f), "age": number(f, "age", 18, 65), "last_donation_date": last, **location(f)}

def is_eligible(p):                # enough days since the last donation?
    return p.last_donation_date is None or (date.today() - p.last_donation_date).days >= GAP_DAYS