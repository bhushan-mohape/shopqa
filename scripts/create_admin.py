"""Create an administrator account (use this for the hosted site — never a demo password).

    python -m scripts.create_admin admin@yourdomain.com
The password is asked for interactively and is never echoed or stored in plain text.
"""

import getpass
import sys

from sqlalchemy import select


def main() -> None:
    from app.database import SessionLocal
    from app.models import Role, User
    from app.schemas import _check_password
    from app.security import hash_password
    from app.seed import seed_roles

    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.create_admin <email>")
    email = sys.argv[1].strip().lower()
    password = getpass.getpass("New admin password: ")
    try:
        _check_password(password)
    except ValueError as e:
        sys.exit(str(e))
    if password != getpass.getpass("Repeat password: "):
        sys.exit("Passwords do not match.")
    with SessionLocal() as db:
        roles = seed_roles(db)
        if db.scalar(select(User).where(User.email == email)):
            sys.exit("A user with this email already exists.")
        user = User(first_name="Site", last_name="Admin", email=email, password_hash=hash_password(password))
        user.roles.append(roles["admin"])
        db.add(user)
        db.commit()
    print(f"Admin {email} created.")


if __name__ == "__main__":
    main()
