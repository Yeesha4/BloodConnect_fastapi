from getpass import getpass
from app.core import hash_password
from app.db import SessionLocal
from app.models import User

email, password = input("Admin email: ").strip().lower(), getpass("Password (8+ characters): ")
if len(password) < 8:
    raise SystemExit("Password too short.")
with SessionLocal() as db:
    db.add(User(full_name="Administrator", email=email, phone="0000000000",
                password_hash=hash_password(password), role="admin"))
    db.commit()
print("Admin created.")