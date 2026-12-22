"""Create/upgrade the database schema and load seed data.

    python -m scripts.setup_db            # migrate + seed (demo accounts unless production)
    python -m scripts.setup_db --reset    # local only: delete the SQLite file first
"""

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    from app.config import get_settings

    settings = get_settings()
    if "--reset" in sys.argv:
        if settings.is_production or not settings.database_url.startswith("sqlite:///"):
            sys.exit("--reset is only allowed for a local SQLite database.")
        db_file = Path(settings.database_url.removeprefix("sqlite:///"))
        db_file.unlink(missing_ok=True)
        print(f"Deleted {db_file}")

    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")

    from app import seed
    from app.database import SessionLocal

    with SessionLocal() as db:
        seed.run(db)
    print("Database ready.")
    if settings.seed_demo_accounts and not settings.is_production:
        print(f"Demo logins: customer1@example.com / {seed.DEMO_CUSTOMER_PASSWORD}  "
              f"(customer1..customer10)\n             qa@example.com / {seed.DEMO_QA_PASSWORD}\n"
              f"             admin@example.com / {seed.DEMO_ADMIN_PASSWORD}")


if __name__ == "__main__":
    main()
