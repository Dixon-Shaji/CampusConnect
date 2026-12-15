"""Application configuration and filesystem paths."""

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("CAMPUS_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(os.getenv("CAMPUS_DB_PATH", str(DATA_DIR / "campus.db")))
UPLOAD_DIR = Path(os.getenv("CAMPUS_UPLOAD_DIR", str(BASE_DIR / "uploads")))
STATIC_DIR = BASE_DIR / "static"

# Use configured secret or generate an ephemeral per-process secret for local dev.
SECRET_KEY = os.getenv("CAMPUS_SECRET_KEY") or secrets.token_hex(32)
TOKEN_TTL_SECONDS = int(os.getenv("CAMPUS_TOKEN_TTL_SECONDS", "86400"))
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB upload cap

VALID_ROLES = ("student", "admin")
VALID_STATUSES = ("Pending", "In Progress", "Resolved")
VALID_CATEGORIES = (
    "Maintenance",
    "Student Services",
    "Lost & Found",
    "IT & Wi-Fi",
    "Other",
)
VALID_ANNOUNCEMENT_TYPES = ("Announcement", "Event")
