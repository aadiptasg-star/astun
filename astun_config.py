"""Local, user-controlled ASTUN settings. Never commit the real .env."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

def env_flag(name, default=False):
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}

def env_path(name, default):
    path = Path(os.path.expandvars(os.getenv(name) or str(default))).expanduser()
    return path if path.is_absolute() else ROOT / path

def allowed_roots():
    # The user explicitly opts in to additional directories, separated by semicolons.
    raw = os.getenv("ASTUN_ALLOWED_ROOTS", "")
    roots = [Path(os.path.expandvars(item.strip())).expanduser() for item in raw.split(";") if item.strip()]
    return tuple(path.resolve() for path in roots or [ROOT / "workspace"])

def phone_adb_prefix():
    serial = os.getenv("ASTUN_PHONE_SERIAL", "").strip()
    return ["-s", serial] if serial else []
