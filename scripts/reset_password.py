"""Set a new password for an existing ShopQA account on the online database.

    python -m scripts.reset_password      (or double-click reset-password.bat)

Asks for the Supabase connection string (hidden), the account email and the new
password (hidden, typed twice). Also logs the account out everywhere and clears
its failed-login lock.
"""

import getpass
import os
import re
import sys


def main() -> None:
    print("=" * 60)
    print(" ShopQA - reset an account password")
    print("=" * 60 + "\n")
    from scripts.setup_production import ask_database_url

    os.environ["DATABASE_URL"] = ask_database_url()
    os.environ["APP_ENV"] = "production"
    os.environ["LOG_LEVEL"] = "WARNING"

    from sqlalchemy import delete, select, update

    from app.database import SessionLocal, utcnow
    from app.models import LoginAttempt, RefreshToken, User
    from app.schemas import _check_password
    from app.security import hash_password

    email = ""
    while not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        email = input("\nAccount email: ").strip().lower()

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            sys.exit(f"No account found for {email}.")
        print(f"Found: {user.first_name} {user.last_name} (roles: {', '.join(user.role_names)})")
        while True:
            password = getpass.getpass("New password (hidden): ")
            try:
                _check_password(password)
            except ValueError as e:
                print(f"  {e}")
                continue
            if password != getpass.getpass("Repeat new password: "):
                print("  Passwords do not match. Try again.")
                continue
            break
        user.password_hash = hash_password(password)
        db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
                   .values(revoked_at=utcnow()))
        db.execute(delete(LoginAttempt).where(LoginAttempt.email == email, LoginAttempt.success.is_(False)))
        db.commit()
    print(f"\nPassword updated for {email}. You can log in now. Close this window.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
