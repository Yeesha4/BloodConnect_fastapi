from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, func, select
from .core import *
from .models import BloodRequest, DonorProfile, UserSession

router = APIRouter(prefix="/admin", dependencies=[Depends(require("admin"))])

@router.get("")
def dashboard(request: Request, db=Depends(get_db)):
    def count(model, *where): return db.scalar(select(func.count()).select_from(model).where(*where))
    stats = {
        "Total users": count(User), "Donors": count(User, User.role == "donor"),
        "Recipients": count(User, User.role == "recipient"),
        "Verified donors": count(DonorProfile, DonorProfile.verification == "Verified"),
        "Pending verification": count(DonorProfile, DonorProfile.verification == "Pending"),
        "Blood requests": count(BloodRequest), "Open requests": count(BloodRequest, BloodRequest.status == "Open"),
        "Fulfilled requests": count(BloodRequest, BloodRequest.status == "Fulfilled")}
    return render(request, "admin.html", stats=stats)

@router.get("/donors")
def donors(request: Request, verification: str = "", db=Depends(get_db)):
    q = select(DonorProfile)
    if verification:
        q = q.where(DonorProfile.verification == verification)
    return render(request, "admin_donors.html", donors=db.scalars(q).all())

@router.post("/donors/{donor_id}/verify")
def verify(donor_id: int, f=Depends(form_data), db=Depends(get_db)):
    p = db.get(DonorProfile, donor_id)
    if not p or f.get("decision") not in ("Verified", "Rejected"):
        raise HTTPException(400, "Invalid verification request.")
    p.verification = f["decision"]
    db.commit()
    return redirect("/admin/donors")

@router.get("/users")
def users(request: Request, db=Depends(get_db)):
    return render(request, "admin_users.html", users=db.scalars(select(User).order_by(User.id)).all())

@router.post("/users/{user_id}/toggle")            # activate / deactivate
def toggle(user_id: int, db=Depends(get_db)):
    u = db.get(User, user_id)
    if not u or u.role == "admin":
        raise HTTPException(400, "This account cannot be changed.")
    u.is_active = not u.is_active
    if not u.is_active:
        db.execute(delete(UserSession).where(UserSession.user_id == u.id))
    db.commit()
    return redirect("/admin/users")