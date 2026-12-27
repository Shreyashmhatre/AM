from __future__ import annotations

import os
import secrets
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import BACKUP_DIR, DB_PATH, ensure_dirs
from app.security import hash_password


def get_conn() -> sqlite3.Connection:
    ensure_dirs()
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('super_admin', 'business_admin', 'customer')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('farm_land', 'plot', 'flat', 'bungalow', 'shop', 'rental')),
    listing_type TEXT NOT NULL CHECK (listing_type IN ('sale', 'rent')) DEFAULT 'sale',
    status TEXT NOT NULL CHECK (status IN ('draft', 'available', 'pending', 'sold', 'rented')) DEFAULT 'available',
    description TEXT DEFAULT '',
    price REAL,
    show_price_public INTEGER NOT NULL DEFAULT 1,
    area_value REAL,
    area_unit TEXT NOT NULL CHECK (area_unit IN ('acre', 'guntha', 'hectare', 'sqft', 'sqm')) DEFAULT 'sqft',
    rooms TEXT DEFAULT '',
    district TEXT NOT NULL DEFAULT 'Amravati',
    taluka TEXT DEFAULT '',
    village TEXT DEFAULT '',
    landmark TEXT DEFAULT '',
    -- Land & Farm specific public details
    land_type TEXT DEFAULT '',
    water_source TEXT DEFAULT '',
    road_access TEXT DEFAULT '',
    electricity TEXT DEFAULT '',
    is_featured INTEGER NOT NULL DEFAULT 0,
    -- STRICTLY ADMIN-ONLY PRIVATE FIELDS (never returned to public/customers)
    owner_name_private TEXT DEFAULT '',
    owner_phone_private TEXT DEFAULT '',
    survey_no_private TEXT DEFAULT '',
    min_price_private REAL,
    private_notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS property_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER NOT NULL,
    filename TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS enquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER,
    user_id INTEGER,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL,
    enquiry_type TEXT NOT NULL CHECK (enquiry_type IN ('enquiry', 'site_visit', 'sell_request')) DEFAULT 'enquiry',
    preferred_date TEXT DEFAULT '',
    message TEXT DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('new', 'contacted', 'visit_scheduled', 'closed')) DEFAULT 'new',
    admin_note TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS sub_brokers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    area TEXT DEFAULT '',
    default_split_pct REAL NOT NULL DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    property_id INTEGER,
    deal_title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'farm_land',
    location TEXT DEFAULT '',
    deal_date TEXT NOT NULL,
    deal_value REAL NOT NULL DEFAULT 0,
    -- Commission settings: % or flat ₹ override
    buyer_comm_pct REAL NOT NULL DEFAULT 0,
    buyer_comm_flat REAL,
    seller_comm_pct REAL NOT NULL DEFAULT 0,
    seller_comm_flat REAL,
    buyer_due REAL NOT NULL DEFAULT 0,
    seller_due REAL NOT NULL DEFAULT 0,
    total_brokerage_due REAL NOT NULL DEFAULT 0,
    buyer_name TEXT DEFAULT '',
    buyer_phone TEXT DEFAULT '',
    seller_name TEXT DEFAULT '',
    seller_phone TEXT DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('token', 'agreement', 'registered', 'closed')) DEFAULT 'token',
    is_historical INTEGER NOT NULL DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS brokerage_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER NOT NULL,
    payer_type TEXT NOT NULL CHECK (payer_type IN ('buyer', 'seller')),
    amount REAL NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('cash', 'upi', 'bank')) DEFAULT 'cash',
    paid_at TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS deal_sub_brokers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id INTEGER NOT NULL,
    sub_broker_id INTEGER NOT NULL,
    split_pct REAL NOT NULL DEFAULT 0,
    flat_amount REAL,
    amount_due REAL NOT NULL DEFAULT 0,
    amount_paid REAL NOT NULL DEFAULT 0,
    paid_at TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE CASCADE,
    FOREIGN KEY (sub_broker_id) REFERENCES sub_brokers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS message_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient_name TEXT NOT NULL,
    recipient_phone TEXT NOT NULL,
    template_type TEXT NOT NULL DEFAULT 'general',
    message_text TEXT NOT NULL,
    property_id INTEGER,
    deal_id INTEGER,
    sent_by TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (property_id) REFERENCES properties(id) ON DELETE SET NULL,
    FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE SET NULL
);
"""


def compute_commission(
    deal_value: float,
    buyer_comm_pct: float = 0,
    buyer_comm_flat: float | None = None,
    seller_comm_pct: float = 0,
    seller_comm_flat: float | None = None,
) -> tuple[float, float, float]:
    buyer_due = float(buyer_comm_flat) if buyer_comm_flat is not None else round(deal_value * buyer_comm_pct / 100.0, 2)
    seller_due = float(seller_comm_flat) if seller_comm_flat is not None else round(deal_value * seller_comm_pct / 100.0, 2)
    return buyer_due, seller_due, round(buyer_due + seller_due, 2)


def init_db(seed_demo: bool = True) -> dict[str, Any]:
    ensure_dirs()
    created_credentials_note: dict[str, Any] = {}
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)

        # Ensure the two admin accounts exist (Shreyash & Ajay Mhatre).
        # Password comes from MHATRE_ADMIN_PASSWORD env var or a freshly generated local password saved to data/.initial_admin_pass.
        admin_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role IN ('super_admin', 'business_admin')"
        ).fetchone()[0]
        if admin_count == 0:
            env_pw = os.environ.get("MHATRE_ADMIN_PASSWORD", "").strip()
            init_pw = env_pw or secrets.token_urlsafe(9)
            pw_hash = hash_password(init_pw)
            admins = [
                ("Shreyash Mhatre", "8080072849", pw_hash, "super_admin"),
                ("Ajay Mhatre (Papa)", "9403865435", pw_hash, "business_admin"),
                ("Ajay Mhatre (Office)", "9284336130", pw_hash, "business_admin"),
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO users (name, phone, password_hash, role) VALUES (?, ?, ?, ?)",
                admins,
            )
            if not env_pw:
                pw_file = DB_PATH.parent / ".initial_admin_pass"
                pw_file.write_text(
                    "Initial local admin login password (change it after first login):\n"
                    f"Password: {init_pw}\n"
                    "Admin phones: 8080072849 (Shreyash), 9403865435 (Ajay Mhatre), 9284336130 (Ajay Mhatre)\n",
                    encoding="utf-8",
                )
                try:
                    os.chmod(pw_file, 0o600)
                except OSError:
                    pass
                created_credentials_note["initial_admin_file"] = str(pw_file)
                created_credentials_note["initial_admin_password"] = init_pw

        if seed_demo:
            prop_count = conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0]
            if prop_count == 0:
                _seed_sample_data(conn)

        conn.commit()
    return created_credentials_note


def _seed_sample_data(conn: sqlite3.Connection) -> None:
    sample_props = [
        (
            "4.5 Acre Irrigated Farm Land – Dhamangaon Road",
            "farm_land",
            "sale",
            "available",
            "Fertile black-soil agricultural farm near Dhamangaon Railway. Suitable for cotton, soybean, orange orchard or farmhouse. Clear title (demo listing — replace with real property).",
            4500000,
            1,
            4.5,
            "acre",
            "",
            "Amravati",
            "Dhamangaon Railway",
            "Dhakulgaon",
            "Near main approach road",
            "Irrigated",
            "Well + Borewell",
            "Tar Road Touch",
            "Available (3-Phase)",
            1,
            "Demo Owner A",
            "9000000001",
            "Gat No. 112 (Sample)",
            4200000,
            "Sample farm listing for testing admin privacy.",
        ),
        (
            "2 Acre Road-Touch Farm – Ideal for Orchard",
            "farm_land",
            "sale",
            "available",
            "Square shape agricultural plot with year-round water availability and easy tractor access. (Demo listing)",
            2200000,
            1,
            2,
            "acre",
            "",
            "Amravati",
            "Chandur Railway",
            "Talegaon Area",
            "4 km from highway",
            "Irrigated",
            "Borewell",
            "Kachha + Tar Nearby",
            "Available",
            1,
            "Demo Owner B",
            "9000000002",
            "Gat No. 45/2 (Sample)",
            2000000,
            "Sample farm listing.",
        ),
        (
            "1,500 Sq. Ft. NA Residential Plot – Camp Area",
            "plot",
            "sale",
            "available",
            "Corner NA layout plot in peaceful residential colony with wide internal road and drainage. (Demo listing)",
            2850000,
            1,
            1500,
            "sqft",
            "",
            "Amravati",
            "Amravati",
            "Camp / Arjun Nagar",
            "Near Main Park",
            "NA Plot",
            "Municipal Line",
            "Tar Road Touch",
            "Available",
            1,
            "Demo Owner C",
            "9000000003",
            "Plot 18 (Sample)",
            2650000,
            "Sample plot listing.",
        ),
        (
            "2 BHK Spacious Flat – Near Sai Nagar",
            "flat",
            "sale",
            "pending",
            "Well-ventilated 2 BHK family flat on 3rd floor with lift, covered parking and balcony. (Demo listing)",
            3400000,
            1,
            1050,
            "sqft",
            "2 BHK",
            "Amravati",
            "Amravati",
            "Sai Nagar",
            "Near Market",
            "",
            "Corporation Water",
            "Tar Road Touch",
            "Available",
            0,
            "Demo Owner D",
            "9000000004",
            "Flat 302 (Sample)",
            3250000,
            "Negotiation in progress.",
        ),
        (
            "3 BHK Independent Bungalow – Badnera Road",
            "bungalow",
            "sale",
            "sold",
            "Modern duplex bungalow with garden space and parking. Recently closed deal. (Demo listing)",
            6200000,
            0,
            2100,
            "sqft",
            "3 BHK",
            "Amravati",
            "Amravati",
            "Badnera Road",
            "Near Bus Stop",
            "",
            "Borewell + Municipal",
            "Tar Road Touch",
            "Available",
            0,
            "Demo Owner E",
            "9000000005",
            "Plot 7 (Sample)",
            6000000,
            "Sold example.",
        ),
        (
            "Ground Floor Shop on Rent – Main Market",
            "shop",
            "rent",
            "available",
            "Prime commercial shop suitable for medical, kirana or office use with good footfall. (Demo listing)",
            14000,
            1,
            320,
            "sqft",
            "",
            "Amravati",
            "Dhamangaon Railway",
            "Main Bazaar",
            "Opposite Bus Stand",
            "",
            "Municipal Line",
            "Main Market Road",
            "Available",
            0,
            "Demo Owner F",
            "9000000006",
            "Shop 4 (Sample)",
            12000,
            "Rental shop sample.",
        ),
    ]
    conn.executemany(
        """
        INSERT INTO properties (
            title, category, listing_type, status, description, price, show_price_public,
            area_value, area_unit, rooms, district, taluka, village, landmark,
            land_type, water_source, road_access, electricity, is_featured,
            owner_name_private, owner_phone_private, survey_no_private, min_price_private, private_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_props,
    )

    # Sample Sub-Brokers
    conn.executemany(
        "INSERT INTO sub_brokers (name, phone, area, default_split_pct, notes) VALUES (?, ?, ?, ?, ?)",
        [
            ("Ramesh Patil (Sample)", "9000000011", "Dhamangaon Railway", 25, "Farm land associate"),
            ("Suresh Deshmukh (Sample)", "9000000012", "Amravati City", 20, "Plots & flats associate"),
        ],
    )

    # Sample Deals (including historical deal + pending brokerage!)
    b_due1, s_due1, t_due1 = compute_commission(6200000, 1.5, None, 1.5, None)
    b_due2, s_due2, t_due2 = compute_commission(3800000, 2.0, None, 2.0, None)

    cur1 = conn.execute(
        """
        INSERT INTO deals (
            property_id, deal_title, category, location, deal_date, deal_value,
            buyer_comm_pct, seller_comm_pct, buyer_due, seller_due, total_brokerage_due,
            buyer_name, buyer_phone, seller_name, seller_phone, status, is_historical, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            5,
            "3 BHK Bungalow – Badnera Road (Sample Deal)",
            "bungalow",
            "Badnera Road, Amravati",
            "2026-11-12",
            6200000,
            1.5,
            1.5,
            b_due1,
            s_due1,
            t_due1,
            "Demo Buyer 1",
            "9000000021",
            "Demo Owner E",
            "9000000005",
            "registered",
            0,
            "Seller settled, buyer balance pending.",
        ),
    )
    deal1_id = cur1.lastrowid
    conn.executemany(
        "INSERT INTO brokerage_payments (deal_id, payer_type, amount, mode, paid_at, note) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (deal1_id, "seller", 93000, "bank", "2026-11-15", "Full seller brokerage received"),
            (deal1_id, "buyer", 50000, "upi", "2026-11-18", "Partial buyer brokerage"),
        ],
    )
    conn.execute(
        "INSERT INTO deal_sub_brokers (deal_id, sub_broker_id, split_pct, amount_due, amount_paid, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (deal1_id, 2, 20, round(t_due1 * 0.20, 2), 20000, "Partial payout done"),
    )

    cur2 = conn.execute(
        """
        INSERT INTO deals (
            property_id, deal_title, category, location, deal_date, deal_value,
            buyer_comm_pct, seller_comm_pct, buyer_due, seller_due, total_brokerage_due,
            buyer_name, buyer_phone, seller_name, seller_phone, status, is_historical, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            None,
            "6 Acre Cotton Farm – Old Record (Sample)",
            "farm_land",
            "Dhakulgaon, Dhamangaon Railway",
            "2026-08-20",
            3800000,
            2.0,
            2.0,
            b_due2,
            s_due2,
            t_due2,
            "Demo Buyer 2",
            "9000000022",
            "Demo Seller 2",
            "9000000023",
            "closed",
            1,
            "Previous closed agricultural land deal.",
        ),
    )
    deal2_id = cur2.lastrowid
    conn.executemany(
        "INSERT INTO brokerage_payments (deal_id, payer_type, amount, mode, paid_at, note) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (deal2_id, "buyer", 76000, "cash", "2026-08-25", "Buyer brokerage paid"),
            (deal2_id, "seller", 76000, "cash", "2026-08-26", "Seller brokerage paid"),
        ],
    )
    conn.execute(
        "INSERT INTO deal_sub_brokers (deal_id, sub_broker_id, split_pct, amount_due, amount_paid, paid_at, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (deal2_id, 1, 25, round(t_due2 * 0.25, 2), round(t_due2 * 0.25, 2), "2026-08-28", "Settled in full"),
    )

    conn.execute(
        """
        INSERT INTO enquiries (property_id, customer_name, customer_phone, enquiry_type, preferred_date, message, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            1,
            "Prakash Kadu (Sample)",
            "9000000031",
            "site_visit",
            "2026-12-30",
            "Interested in seeing the 4.5 acre farm near Dhamangaon.",
            "new",
        ),
    )


def create_backup_file() -> Path:
    ensure_dirs()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"mhatre_backup_{stamp}.db"
    # Use SQLite online backup API for a safe, consistent snapshot
    with get_conn() as src:
        dst = sqlite3.connect(str(backup_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
    return backup_path


def get_public_property_columns() -> str:
    """Explicit allow-list so private owner/survey/note columns NEVER leak."""
    return (
        "id, title, category, listing_type, status, description, price, show_price_public, "
        "area_value, area_unit, rooms, district, taluka, village, landmark, "
        "land_type, water_source, road_access, electricity, is_featured, created_at, updated_at"
    )
