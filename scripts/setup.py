from getpass import getpass
from hashlib import pbkdf2_hmac
from pathlib import Path
import secrets


def main():
    root = Path(__file__).resolve().parents[1]
    path = root / ".env"
    if path.exists():
        raise SystemExit(".env already exists. Move it before configuring a new environment.")
    password = getpass("Dashboard operator password (at least 12 characters): ")
    if len(password) < 12 or password != getpass("Confirm operator password: "):
        raise SystemExit("Passwords must match and be at least 12 characters.")
    salt = secrets.token_bytes(16)
    digest = pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    db_password = secrets.token_urlsafe(32)
    values = dict.fromkeys(
        line.split("=", 1)[0] for line in (root / ".env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    values.update(
        POSTGRES_PASSWORD=db_password,
        DATABASE_URL=f"postgresql+psycopg://cyberbee:{db_password}@db/cyberbee",
        DEMO_USERNAME="operator",
        DEMO_PASSWORD_HASH=f"{salt.hex()}:{digest.hex()}",
        SESSION_SIGNING_KEY=secrets.token_urlsafe(48),
    )
    try:
        with path.open("x", encoding="utf-8") as file:
            file.writelines(f"{key}={value}\n" for key, value in values.items())
    except FileExistsError:
        raise SystemExit(".env already exists.")
    print("Created .env. Dashboard username: operator.")


if __name__ == "__main__":
    main()
