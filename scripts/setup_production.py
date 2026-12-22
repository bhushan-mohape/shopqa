"""One-time setup of the hosted (production) database, guided step by step.

    python -m scripts.setup_production      (or double-click setup-production.bat)

Asks for the Supabase connection string (hidden while you paste it), creates the
tables, loads the catalog and coupons (no demo accounts), then creates your admin
login. Nothing is written to disk: the connection string lives only in this process.
"""

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ask_database_url() -> str:
    print("Paste your Supabase 'Transaction pooler' connection string and press Enter.")
    print("(Nothing will show on screen while you paste - that's normal.)\n")
    while True:
        url = getpass.getpass("Connection string: ").strip().strip('"').strip("'")
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
        if "[" in url or "YOUR-" in url.upper():
            print("  It still contains the [YOUR-PASSWORD] placeholder. Put your real password in its place.\n")
            continue
        if not re.match(r"^postgresql\+psycopg://[^:/]+:[^@]+@[^:/]+:\d+/\w+", url):
            print("  That doesn't look like a Supabase connection string. It should look like:")
            print("  postgresql://postgres.xxxx:PASSWORD@aws-...pooler.supabase.com:6543/postgres\n")
            continue
        return url


def run(module: str, env: dict, *args: str) -> None:
    result = subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT, env=env)
    if result.returncode != 0:
        sys.exit(f"\nStopped: '{module}' failed (see the message above).")


def main() -> None:
    print("=" * 60)
    print(" ShopQA - set up the online database")
    print("=" * 60 + "\n")
    env = {**os.environ, "APP_ENV": "production", "DATABASE_URL": ask_database_url(), "LOG_LEVEL": "WARNING"}

    print("\nStep 1 of 2: creating tables and loading products and coupons...")
    run("scripts.setup_db", env)

    print("\nStep 2 of 2: create your admin login.")
    email = ""
    while not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        email = input("Admin email: ").strip()
    run("scripts.create_admin", env, email)

    print("\nAll done. You can close this window.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nCancelled.")
