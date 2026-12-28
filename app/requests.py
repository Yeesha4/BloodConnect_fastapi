from datetime import date
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from .core import *
from .models import BloodRequest, DonorResponse

router = APIRouter()

def can_respond(user, r):
    p = user.donor
    return bool(p and r.status == "Open" and r.required_date >= date.today() and r.blood_group == p.blood_group
                and p.verification == "Verified" and p.is_available and is_eligible(p))

@router.get("/requests/new")
def new_page(request: Request, user=Depends(require("recipient"))):
    return render(request, "request_form.html", data={})

@router.post("/requests/new")
def create(request: Request, f=Depends(form_data), user=Depends(require("recipient")), db=Depends(get_db)):
    try:
        needed = date.fromisoformat(text(f, "required_date"))
        if needed < date.today():
            raise ValueError("Required date cannot be in the past.")
        r = BloodRequest(recipient_id=user.id, blood_group=group(f), units_required=number(f, "units_required", 1, 20),
                         hospital_name=text(f, "hospital_name"), location=text(f, "location"), required_date=needed,
                         description=text(f, "description", 500, required=False))
    except ValueError as e:
        return render(request, "request_form.html", 400, data=f, error=str(e))
    db.add(r); db.commit()
    return redirect(f"/requests/{r.id}")

@router.get("/requests")                           # list of requests
def index(request: Request, status: str = "", user=Depends(require()), db=Depends(get_db)):
    q = select(BloodRequest).order_by(BloodRequest.required_date)
    mine = []
    if user.role == "recipient":
        q = q.where(BloodRequest.recipient_id == user.id)
    elif user.role == "donor":
        q = q.where(BloodRequest.status == "Open", BloodRequest.blood_group == user.donor.blood_group,
                    BloodRequest.required_date >= date.today())
        mine = db.scalars(select(DonorResponse).where(DonorResponse.donor_id == user.id)).all()
    if status:
        q = q.where(BloodRequest.status == status)
    return render(request, "requests.html", items=db.scalars(q).all(), mine=mine, status=status)

def find(db, request_id, user):                    # may this user see it?
    r = db.get(BloodRequest, request_id)
    if not r:
        raise HTTPException(404, "Request not found.")
    mine = next((x for x in r.responses if x.donor_id == user.id), None)
    if not (user.role == "admin" or r.recipient_id == user.id or mine or can_respond(user, r)):
        raise HTTPException(403, "You cannot view this request.")
    return r, mine

@router.get("/requests/{request_id}")
def detail(request_id: int, request: Request, user=Depends(require()), db=Depends(get_db)):
    r, mine = find(db, request_id, user)
    return render(request, "request_detail.html", r=r, mine=mine, allowed=can_respond(user, r) and not mine,
                  manager=user.role == "admin" or r.recipient_id == user.id)

@router.post("/requests/{request_id}/respond")
def respond(request_id: int, user=Depends(require("donor")), db=Depends(get_db)):
    r, mine = find(db, request_id, user)
    if mine or not can_respond(user, r):
        raise HTTPException(400, "You cannot respond to this request.")
    db.add(DonorResponse(donor_id=user.id, request_id=r.id)); db.commit()
    return redirect(f"/requests/{r.id}")

def owned(db, request_id, user):                   # only the owner or admin
    r = db.get(BloodRequest, request_id)
    if not r or (user.role != "admin" and r.recipient_id != user.id):
        raise HTTPException(404, "Request not found.")
    return r

@router.post("/requests/{request_id}/status")
def set_status(request_id: int, f=Depends(form_data), user=Depends(require("recipient", "admin")), db=Depends(get_db)):
    r = owned(db, request_id, user)
    if r.status != "Open" or f.get("status") not in ("Fulfilled", "Closed"):
        raise HTTPException(400, "Only open requests can be marked fulfilled or closed.")
    r.status = f["status"]
    db.commit()
    return redirect(f"/requests/{r.id}")

@router.post("/responses/{response_id}")           # accept or decline a donor
def decide(response_id: int, f=Depends(form_data), user=Depends(require("recipient", "admin")), db=Depends(get_db)):
    x = db.get(DonorResponse, response_id)
    if not x:
        raise HTTPException(404)
    r = owned(db, x.request_id, user)
    if r.status != "Open" or f.get("status") not in ("Accepted", "Declined"):
        raise HTTPException(400, "This response cannot be changed.")
    x.status = f["status"]
    db.commit()
    return redirect(f"/requests/{r.id}")