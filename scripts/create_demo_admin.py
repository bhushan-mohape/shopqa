"""Create (or refresh) a ready-made demo admin login on the online database.

    python -m scripts.create_demo_admin      (or double-click create-demo-admin.bat)

Only asks for the Supabase connection string. The email is fixed and the password
is randomly generated (strong, so strangers can't guess it). Both are saved to
Documents\\shopqa-demo-admin.txt and opened in Notepad - never committed to git.
Running it again gives the account a new password.
"""

import os
import secrets
import string
import subprocess
import sys
from pathlib import Path

DEMO_ADMIN_EMAIL = "demo.admin@example.com"
OUT_FILE = Path.home() / "Documents" / "shopqa-demo-admin.txt"


def make_password() -> str:
    core = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(12))
    return f"Qa{core}#{secrets.randbelow(10)}"  # upper, lower, digit and symbol guaranteed


def main() -> None:
    print("=" * 60)
    print(" ShopQA - create a demo admin login")
    print("=" * 60 + "\n")
    from scripts.setup_production import ask_database_url

    os.environ["DATABASE_URL"] = ask_database_url()
    os.environ["APP_ENV"] = "production"
    os.environ["LOG_LEVEL"] = "WARNING"

    from sqlalchemy import delete, select

    from app.database import SessionLocal
    from app.models import LoginAttempt, User
    from app.schemas import _check_password
    from app.security import hash_password
    from app.seed import seed_roles

    password = make_password()
    _check_password(password)
    with SessionLocal() as db:
        roles = seed_roles(db)
        user = db.scalar(select(User).where(User.email == DEMO_ADMIN_EMAIL))
        if user is None:
            user = User(first_name="Demo", last_name="Admin", email=DEMO_ADMIN_EMAIL, password_hash="")
            db.add(user)
            action = "created"
        else:
            action = "updated (new password)"
        user.password_hash = hash_password(password)
        user.is_active = True
        if roles["admin"] not in user.roles:
            user.roles.append(roles["admin"])
        db.execute(delete(LoginAttempt).where(LoginAttempt.email == DEMO_ADMIN_EMAIL, LoginAttempt.success.is_(False)))
        db.commit()

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(
        "ShopQA demo admin (live site)\n"
        "Login page: https://www.prashantqa.com/shopqa/login.html\n"
        "API docs:   https://www.prashantqa.com/shopqa/docs\n\n"
        f"Email:    {DEMO_ADMIN_EMAIL}\n"
        f"Password: {password}\n\n"
        "Keep this private: it can change products and orders on the live site.\n"
        "Double-click create-demo-admin.bat again any time to get a new password.\n",
        encoding="utf-8",
    )
    print(f"\nDemo admin {action}.")
    print(f"Email and password saved to: {OUT_FILE}")
    if os.name == "nt":
        subprocess.Popen(["notepad.exe", str(OUT_FILE)])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
