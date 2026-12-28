from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .core import *
from .models import DonorProfile, RecipientProfile

router = APIRouter()

@router.get("/")
def home(request: Request):
    return render(request, "home.html")

@router.get("/register/{role}")                    # show the form
def register_page(role: str, request: Request):
    if role not in ("donor", "recipient"):
        raise HTTPException(404)
    return render(request, "profile_form.html", role=role, data={}, register=True)

@router.post("/register/{role}")                   # save the new user
def register(role: str, request: Request, f=Depends(form_data), db=Depends(get_db)):
    if role not in ("donor", "recipient"):
        raise HTTPException(404)
    try:
        email = text(f, "email", 150).lower()
        password = str(f.get("password", ""))
        if "@" not in email or not 8 <= len(password) <= 128:
            raise ValueError("Enter a valid email and a password of 8 to 128 characters.")
        user = User(email=email, password_hash=hash_password(password), role=role, **contact(f))
        if role == "donor":
            user.donor = DonorProfile(**donor_fields(f))
        else:
            user.recipient = RecipientProfile(**location(f))
        db.add(user); db.commit()
    except (ValueError, IntegrityError) as e:
        db.rollback()
        msg = "That email is already registered." if isinstance(e, IntegrityError) else str(e)
        return render(request, "profile_form.html", 400, role=role, data=f, register=True, error=msg)
    return redirect("/login")

@router.get("/login")
def login_page(request: Request):
    return render(request, "login.html")

@router.post("/login")
def login(request: Request, f=Depends(form_data), db=Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(f.get("email", "")).strip().lower()))
    password = str(f.get("password", ""))[:128]
    if not user or not user.is_active or not check_password(password, user.password_hash):
        return render(request, "login.html", 400, error="Email or password is incorrect, or the account is inactive.")
    new_session(request, db, user.id)
    return redirect({"admin": "/admin", "donor": "/donor/profile", "recipient": "/requests"}[user.role])

@router.post("/logout")
def logout(request: Request, db=Depends(get_db)):
    new_session(request, db)
    return redirect("/")