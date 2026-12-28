from getpass import getpass
from sqlalchemy import delete, select
from app.core import hash_password
from app.db import SessionLocal
from app.models import User, UserSession

email = input("Admin email: ").strip().lower()
password = getpass("New password (8+ characters): ")

if not 8 <= len(password) <= 128:
    raise SystemExit("Password must be 8 to 128 characters.")
if password != getpass("Type it again: "):
    raise SystemExit("Passwords do not match.")

with SessionLocal() as db:
    admin = db.scalar(select(User).where(User.email == email, User.role == "admin"))
    if not admin:
        raise SystemExit("No admin found with that email.")
    admin.password_hash = hash_password(password)                        # save the new password
    db.execute(delete(UserSession).where(UserSession.user_id == admin.id))  # log out old logins
    db.commit()

print("Admin password changed.")