from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("MHATRE_DB_PATH", str(DATA_DIR / "mhatre.db")))
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
BACKUP_DIR = BASE_DIR / "backups"
SECRET_FILE = DATA_DIR / ".session_secret"

BUSINESS_NAME = "Mhatre Property Connect"
BROKER_BRAND = "Ajay Mhatre · Real Estate Broker"
REGION_LABEL = "Serving Amravati Region"
TAGLINE = "Trusted Deals · Genuine Guidance"
# Official public business contact numbers (from the AM business card)
PUBLIC_PHONE_PRIMARY = "9284336130"
PUBLIC_PHONE_SECONDARY = "9403865435"
WHATSAPP_PRIMARY = "919284336130"

# Allowed upload extensions & max file size (5 MB)
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024

PROPERTY_CATEGORIES = [
    ("farm_land", "Agricultural Land / Farm"),
    ("plot", "Plot (NA / Residential)"),
    ("flat", "Flat / Apartment"),
    ("bungalow", "Bungalow / House"),
    ("shop", "Shop / Commercial"),
    ("rental", "Rental"),
]
CATEGORY_LABELS = dict(PROPERTY_CATEGORIES)

AREA_UNITS = [
    ("acre", "Acre"),
    ("guntha", "Guntha"),
    ("hectare", "Hectare"),
    ("sqft", "Sq. Ft."),
    ("sqm", "Sq. Meter"),
]
UNIT_LABELS = dict(AREA_UNITS)

LISTING_STATUSES = [
    ("available", "Available"),
    ("pending", "Pending / Negotiation"),
    ("sold", "Sold"),
    ("rented", "Rented"),
    ("draft", "Draft (Admin Only)"),
]
STATUS_LABELS = dict(LISTING_STATUSES)

DEAL_STATUSES = [
    ("token", "Token / Advance"),
    ("agreement", "Agreement Done"),
    ("registered", "Registry Completed"),
    ("closed", "Closed / Settled"),
]
DEAL_STATUS_LABELS = dict(DEAL_STATUSES)

PAYMENT_MODES = [
    ("cash", "Cash"),
    ("upi", "UPI / PhonePe / GPay"),
    ("bank", "Bank Transfer / Cheque"),
]
PAYMENT_MODE_LABELS = dict(PAYMENT_MODES)


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def get_secret_key() -> str:
    env_key = os.environ.get("MHATRE_SECRET_KEY")
    if env_key:
        return env_key
    ensure_dirs()
    if SECRET_FILE.exists():
        return SECRET_FILE.read_text(encoding="utf-8").strip()
    key = secrets.token_urlsafe(48)
    SECRET_FILE.write_text(key, encoding="utf-8")
    try:
        os.chmod(SECRET_FILE, 0o600)
    except OSError:
        pass
    return key
