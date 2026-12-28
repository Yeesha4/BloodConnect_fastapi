import uuid
from datetime import date, timedelta
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from .core import *
from .models import DonorProfile, User

router = APIRouter()
UPLOADS = BASE / "uploads"
MAGIC = {".pdf": b"%PDF", ".png": b"\x89PNG", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}

@router.get("/donor/profile")
def profile(request: Request, user=Depends(require("donor"))):
    return render(request, "donor.html", p=user.donor, eligible=is_eligible(user.donor))

@router.get("/donor/profile/edit")
@router.get("/recipient/profile")
def edit_page(request: Request, user=Depends(require("donor", "recipient"))):
    if (request.url.path.startswith("/donor")) != (user.role == "donor"):
        raise HTTPException(403)
    p = user.donor or user.recipient
    data = {k: getattr(p, k) for k in p.__table__.columns.keys()}
    data.update(full_name=user.full_name, phone=user.phone)
    return render(request, "profile_form.html", role=user.role, data=data)

@router.post("/donor/profile/edit")
@router.post("/recipient/profile")
def edit(request: Request, f=Depends(form_data), user=Depends(require("donor", "recipient")), db=Depends(get_db)):
    if (request.url.path.startswith("/donor")) != (user.role == "donor"):
        raise HTTPException(403)
    try:
        details = contact(f)
        fields = donor_fields(f) if user.role == "donor" else location(f)
    except ValueError as e:
        return render(request, "profile_form.html", 400, role=user.role, data=f, error=str(e))
    p = user.donor or user.recipient
    if user.role == "donor" and fields["blood_group"] != p.blood_group:
        p.verification = "Pending"                 # admin must check again
    for target, values in ((user, details), (p, fields)):
        for k, v in values.items():
            setattr(target, k, v)
    db.commit()
    return redirect("/donor/profile" if user.role == "donor" else "/requests")

@router.post("/donor/availability")
def availability(f=Depends(form_data), user=Depends(require("donor")), db=Depends(get_db)):
    user.donor.is_available = f.get("available") == "yes"
    db.commit()
    return redirect("/donor/profile")

@router.post("/donor/document")                    # safe file upload
def upload(request: Request, f=Depends(form_data), user=Depends(require("donor")), db=Depends(get_db)):
    file = f.get("document")
    name = getattr(file, "filename", "") or ""
    ext = Path(name).suffix.lower()
    content = file.file.read(2 * 1024 * 1024 + 1) if name else b""
    if ext not in MAGIC or not content.startswith(MAGIC[ext]) or len(content) > 2 * 1024 * 1024:
        return render(request, "donor.html", 400, p=user.donor, eligible=is_eligible(user.donor),
                      error="Upload a PDF, PNG or JPG no larger than 2 MB.")
    new_name = uuid.uuid4().hex + ext              # our own safe file name
    UPLOADS.mkdir(exist_ok=True)
    (UPLOADS / new_name).write_bytes(content)
    if user.donor.document:
        (UPLOADS / user.donor.document).unlink(missing_ok=True)
    user.donor.document, user.donor.verification = new_name, "Pending"
    db.commit()
    return redirect("/donor/profile")

@router.get("/documents/{donor_id}")
def document(donor_id: int, user=Depends(require("donor", "admin")), db=Depends(get_db)):
    p = db.get(DonorProfile, donor_id)
    if not p or not p.document or (user.role != "admin" and p.user_id != user.id):
        raise HTTPException(404)
    return FileResponse(UPLOADS / p.document, filename=p.document)

@router.get("/donors/search")
def search(request: Request, blood_group: str = "", city: str = "", locality: str = "", pin_code: str = "",
           user=Depends(require("recipient", "admin")), db=Depends(get_db)):
    # only active, verified, available and eligible donors
    q = select(DonorProfile).join(User).where(
        User.is_active, DonorProfile.verification == "Verified", DonorProfile.is_available,
        or_(DonorProfile.last_donation_date.is_(None),
            DonorProfile.last_donation_date <= date.today() - timedelta(days=GAP_DAYS)))
    if blood_group:
        q = q.where(DonorProfile.blood_group == blood_group)
    for column, value in ((DonorProfile.city, city), (DonorProfile.locality, locality), (DonorProfile.pin_code, pin_code)):
        if value.strip():
            q = q.where(func.lower(column).contains(value.strip().lower(), autoescape=True))
    filters = dict(blood_group=blood_group, city=city, locality=locality, pin_code=pin_code)
    return render(request, "search.html", donors=db.scalars(q).all(), f=filters)