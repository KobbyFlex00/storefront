"""Vercel build step: update the database and the admin logins before a production deploy goes live.

Vercel runs this after installing requirements.txt (see vercel.json). Preview deployments skip it,
so a branch preview can never change the live store's database.
"""

import os
import subprocess
import sys


def run(*args: str) -> None:
    print("$ flask", " ".join(args), flush=True)
    subprocess.run([sys.executable, "-m", "flask", *args], check=True)  # noqa: S603 (fixed args)


def main() -> None:
    os.environ.setdefault("FLASK_APP", "wsgi.py")
    if os.environ.get("VERCEL_ENV") != "production":
        print("Not a production deploy: skipping database migrations.")
        return
    if not os.environ.get("DATABASE_URL"):
        sys.exit("DATABASE_URL is not set. Add the Neon connection strings in Vercel: Settings, Environment Variables.")
    run("db", "upgrade")
    run("ensure-admin")


if __name__ == "__main__":
    main()
