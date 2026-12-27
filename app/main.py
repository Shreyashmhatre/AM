from __future__ import annotations

import csv
import io
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image, UnidentifiedImageError

from app.config import (
    ALLOWED_IMAGE_EXTS,
    AREA_UNITS,
    BACKUP_DIR,
    BROKER_BRAND,
    BUSINESS_NAME,
    CATEGORY_LABELS,
    DEAL_STATUS_LABELS,
    DEAL_STATUSES,
    LISTING_STATUSES,
    MAX_IMAGE_BYTES,
    PAYMENT_MODE_LABELS,
    PAYMENT_MODES,
    PROPERTY_CATEGORIES,
    PUBLIC_PHONE_PRIMARY,
    PUBLIC_PHONE_SECONDARY,
    REGION_LABEL,
    STATUS_LABELS,
    TAGLINE,
    UNIT_LABELS,
    UPLOAD_DIR,
    WHATSAPP_PRIMARY,
    ensure_dirs,
)
from app.database import (
    compute_commission,
    create_backup_file,
    get_conn,
    get_public_property_columns,
    init_db,
)
from app.formatting import (
    build_pending_brokerage_message,
    build_property_share_message,
    format_area,
    format_inr,
    format_inr_short,
    wa_link,
)
from app.security import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    create_session_token,
    hash_password,
    is_admin,
    normalize_phone,
    read_session,
    verify_password,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_dirs()
    note = init_db(seed_demo=True)
    if note.get("initial_admin_file"):
        print("\n" + "=" * 64)
        print("FIRST RUN: Initial local admin credentials saved to:")
        print(f"  {note['initial_admin_file']}")
        print(f"  Password: {note['initial_admin_password']}")
        print("  Admin phones: 8080072849 (Shreyash), 9403865435 / 9284336130 (Ajay Mhatre)")
        print("=" * 64 + "\n")
    yield


app = FastAPI(title=BUSINESS_NAME, lifespan=lifespan)

BASE_DIR = Path(__file__).resolve().parent.parent
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

# Register Jinja globals / filters
templates.env.globals.update(
    BUSINESS_NAME=BUSINESS_NAME,
    BROKER_BRAND=BROKER_BRAND,
    REGION_LABEL=REGION_LABEL,
    TAGLINE=TAGLINE,
    PUBLIC_PHONE_PRIMARY=PUBLIC_PHONE_PRIMARY,
    PUBLIC_PHONE_SECONDARY=PUBLIC_PHONE_SECONDARY,
    WHATSAPP_PRIMARY=WHATSAPP_PRIMARY,
    PROPERTY_CATEGORIES=PROPERTY_CATEGORIES,
    CATEGORY_LABELS=CATEGORY_LABELS,
    AREA_UNITS=AREA_UNITS,
    UNIT_LABELS=UNIT_LABELS,
    LISTING_STATUSES=LISTING_STATUSES,
    STATUS_LABELS=STATUS_LABELS,
    DEAL_STATUSES=DEAL_STATUSES,
    DEAL_STATUS_LABELS=DEAL_STATUS_LABELS,
    PAYMENT_MODES=PAYMENT_MODES,
    PAYMENT_MODE_LABELS=PAYMENT_MODE_LABELS,
    format_inr=format_inr,
    format_inr_short=format_inr_short,
    format_area=format_area,
    wa_link=wa_link,
    today_iso=lambda: date.today().isoformat(),
)


def _lang(request: Request) -> str:
    val = request.cookies.get("mhatre_lang", "en")
    return "mr" if val == "mr" else "en"


LABELS = {
    "en": {
        "nav_properties": "Properties",
        "nav_farms": "Land & Farms",
        "nav_admin": "Admin Panel",
        "nav_enquiries": "My Enquiries",
        "nav_login": "Login",
        "nav_logout": "Logout",
        "install_app": "Install App",
        "hero_title": "Buy, Sell & Rent with Trust — Farms, Land, Plots & Homes",
        "hero_sub": "brings verified agricultural land, farms, plots, flats, bungalows, shops, and rentals across Amravati, Dhamangaon Railway & nearby villages directly to your phone.",
        "cta_farms": "Explore Farms & Land",
        "cta_all": "Browse All Properties",
        "cta_wa": "WhatsApp Broker",
        "sec_types": "Browse by Property Type",
        "sec_featured": "Featured & Available Properties",
        "view_all": "View All →",
        "view_details": "View Details",
        "adm_dashboard": "Dashboard",
        "adm_properties": "Properties",
        "adm_enquiries": "Enquiries",
        "adm_deals": "Deal Records",
        "adm_pending": "Pending Brokerage",
        "adm_subs": "Sub-Brokers",
        "adm_messages": "WhatsApp Msg",
        "adm_backup": "Backup & Security",
    },
    "mr": {
        "nav_properties": "मालमत्ता",
        "nav_farms": "शेतजमीन",
        "nav_admin": "अ‍ॅडमिन पॅनल",
        "nav_enquiries": "माझी चौकशी",
        "nav_login": "लॉगिन",
        "nav_logout": "बाहेर पडा",
        "install_app": "अ‍ॅप इन्स्टॉल करा",
        "hero_title": "विश्वासाने खरेदी, विक्री व भाडे — शेतजमीन, प्लॉट आणि घरे",
        "hero_sub": "अमरावती, धामणगाव रेल्वे आणि आजूबाजूच्या गावांमधील खात्रीशीर शेतजमीन, प्लॉट्स, फ्लॅट्स, बंगले, दुकाने आणि भाड्याच्या जागा आता थेट तुमच्या मोबाईलवर.",
        "cta_farms": "शेतजमीन पहा",
        "cta_all": "सर्व मालमत्ता पहा",
        "cta_wa": "व्हॉट्सअ‍ॅप संपर्क",
        "sec_types": "मालमत्तेचा प्रकार निवडा",
        "sec_featured": "निवडक व उपलब्ध मालमत्ता",
        "view_all": "सर्व पहा →",
        "view_details": "माहिती पहा",
        "adm_dashboard": "डॅशबोर्ड",
        "adm_properties": "मालमत्ता",
        "adm_enquiries": "चौकशी",
        "adm_deals": "व्यवहार नोंदी",
        "adm_pending": "बाकी दलाली",
        "adm_subs": "सह-ब्रोकर",
        "adm_messages": "व्हॉट्सअ‍ॅप मेसेज",
        "adm_backup": "बॅकअप व सुरक्षा",
    },
}


def _ctx(request: Request, **extra: Any) -> dict[str, Any]:
    user = read_session(request)
    lang = _lang(request)
    base = {
        "request": request,
        "user": user,
        "user_is_admin": is_admin(user),
        "lang": lang,
        "t": LABELS[lang],
        "flash": request.query_params.get("msg", ""),
        "flash_type": request.query_params.get("type", "success"),
        "active_path": request.url.path,
    }
    base.update(extra)
    return base


def _require_admin(request: Request) -> dict[str, Any]:
    user = read_session(request)
    if not is_admin(user):
        raise HTTPException(status_code=303, headers={"Location": "/login?next=" + request.url.path + "&msg=Admin+login+required&type=error"})
    return user  # type: ignore[return-value]


def _require_user(request: Request) -> dict[str, Any]:
    user = read_session(request)
    if not user:
        raise HTTPException(status_code=303, headers={"Location": "/login?next=" + request.url.path})
    return user


def _attach_images(conn, props: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not props:
        return props
    ids = [p["id"] for p in props]
    placeholders = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT id, property_id, filename, is_primary FROM property_images WHERE property_id IN ({placeholders}) ORDER BY is_primary DESC, id ASC",
        ids,
    ).fetchall()
    by_prop: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        by_prop.setdefault(r["property_id"], []).append(dict(r))
    for p in props:
        imgs = by_prop.get(p["id"], [])
        p["images"] = imgs
        p["primary_image"] = imgs[0]["filename"] if imgs else None
    return props


def _parse_float(raw: str | None, default: float | None = None) -> float | None:
    if raw is None:
        return default
    cleaned = raw.strip().replace(",", "")
    if not cleaned:
        return default
    try:
        return float(cleaned)
    except ValueError:
        return default


def _save_uploaded_images(conn, property_id: int, files: list[UploadFile]) -> int:
    ensure_dirs()
    saved = 0
    existing_count = conn.execute(
        "SELECT COUNT(*) FROM property_images WHERE property_id = ?", (property_id,)
    ).fetchone()[0]
    for up in files:
        if not up or not up.filename:
            continue
        ext = Path(up.filename).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            continue
        raw = up.file.read()
        if not raw or len(raw) > MAX_IMAGE_BYTES:
            continue
        try:
            with Image.open(io.BytesIO(raw)) as im:
                im.verify()
        except (UnidentifiedImageError, OSError):
            continue
        safe_name = f"prop_{property_id}_{uuid.uuid4().hex[:10]}{ext}"
        target = UPLOAD_DIR / safe_name
        target.write_bytes(raw)
        is_primary = 1 if (existing_count == 0 and saved == 0) else 0
        conn.execute(
            "INSERT INTO property_images (property_id, filename, is_primary) VALUES (?, ?, ?)",
            (property_id, safe_name, is_primary),
        )
        saved += 1
    return saved


def _safe_next(raw: str | None) -> str:
    if not raw or not raw.startswith("/") or raw.startswith("//"):
        return "/"
    return raw


def _deal_summary_rows(conn, status_filter: str = "") -> tuple[list[dict[str, Any]], dict[str, float]]:
    params: list[Any] = []
    sql = "SELECT * FROM deals"
    if status_filter in dict(DEAL_STATUSES):
        sql += " WHERE status = ?"
        params.append(status_filter)
    sql += " ORDER BY deal_date DESC, id DESC"
    deals = [dict(r) for r in conn.execute(sql, params).fetchall()]

    totals = {
        "deal_count": len(deals),
        "deal_value": 0.0,
        "brokerage_due": 0.0,
        "brokerage_paid": 0.0,
        "brokerage_pending": 0.0,
        "sub_due": 0.0,
        "sub_paid": 0.0,
        "sub_pending": 0.0,
    }
    for d in deals:
        pay_rows = conn.execute(
            "SELECT payer_type, COALESCE(SUM(amount), 0) AS total FROM brokerage_payments WHERE deal_id = ? GROUP BY payer_type",
            (d["id"],),
        ).fetchall()
        paid_map = {r["payer_type"]: float(r["total"]) for r in pay_rows}
        d["buyer_paid"] = paid_map.get("buyer", 0.0)
        d["seller_paid"] = paid_map.get("seller", 0.0)
        d["buyer_pending"] = max(0.0, float(d["buyer_due"]) - d["buyer_paid"])
        d["seller_pending"] = max(0.0, float(d["seller_due"]) - d["seller_paid"])
        d["total_paid"] = d["buyer_paid"] + d["seller_paid"]
        d["total_pending"] = max(0.0, float(d["total_brokerage_due"]) - d["total_paid"])

        sub_row = conn.execute(
            "SELECT COALESCE(SUM(amount_due), 0) AS sd, COALESCE(SUM(amount_paid), 0) AS sp, COUNT(*) AS sc FROM deal_sub_brokers WHERE deal_id = ?",
            (d["id"],),
        ).fetchone()
        d["sub_due"] = float(sub_row["sd"])
        d["sub_paid"] = float(sub_row["sp"])
        d["sub_pending"] = max(0.0, d["sub_due"] - d["sub_paid"])
        d["sub_count"] = int(sub_row["sc"])

        totals["deal_value"] += float(d["deal_value"])
        totals["brokerage_due"] += float(d["total_brokerage_due"])
        totals["brokerage_paid"] += d["total_paid"]
        totals["brokerage_pending"] += d["total_pending"]
        totals["sub_due"] += d["sub_due"]
        totals["sub_paid"] += d["sub_paid"]
        totals["sub_pending"] += d["sub_pending"]

    return deals, totals


# ============================================================
# PUBLIC WEBSITE & CUSTOMER ROUTES
# ============================================================

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    pub_cols = get_public_property_columns()
    with get_conn() as conn:
        featured = [
            dict(r)
            for r in conn.execute(
                f"SELECT {pub_cols} FROM properties WHERE status IN ('available', 'pending') ORDER BY is_featured DESC, id DESC LIMIT 6"
            ).fetchall()
        ]
        _attach_images(conn, featured)

        farm_count = conn.execute(
            "SELECT COUNT(*) FROM properties WHERE category = 'farm_land' AND status IN ('available', 'pending')"
        ).fetchone()[0]
        available_count = conn.execute(
            "SELECT COUNT(*) FROM properties WHERE status IN ('available', 'pending')"
        ).fetchone()[0]
        sold_count = conn.execute(
            "SELECT COUNT(*) FROM properties WHERE status IN ('sold', 'rented')"
        ).fetchone()[0]
        cat_counts = {
            r["category"]: r["c"]
            for r in conn.execute(
                "SELECT category, COUNT(*) AS c FROM properties WHERE status IN ('available', 'pending') GROUP BY category"
            ).fetchall()
        }
    return templates.TemplateResponse(
        request,
        "index.html",
        _ctx(
            request,
            featured=featured,
            farm_count=farm_count,
            available_count=available_count,
            sold_count=sold_count,
            cat_counts=cat_counts,
        ),
    )


@app.get("/properties", response_class=HTMLResponse)
def properties_list(
    request: Request,
    q: str = "",
    category: str = "",
    listing_type: str = "",
    status: str = "active",
    max_price: str = "",
):
    pub_cols = get_public_property_columns()
    clauses = ["status != 'draft'"]
    params: list[Any] = []
    if status == "active":
        clauses.append("status IN ('available', 'pending')")
    elif status == "sold":
        clauses.append("status IN ('sold', 'rented')")

    if category in CATEGORY_LABELS:
        clauses.append("category = ?")
        params.append(category)
    if listing_type in ("sale", "rent"):
        clauses.append("listing_type = ?")
        params.append(listing_type)
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR village LIKE ? OR taluka LIKE ? OR description LIKE ?)")
        params.extend([like, like, like, like])
    mp = _parse_float(max_price)
    if mp is not None and mp > 0:
        clauses.append("show_price_public = 1 AND price IS NOT NULL AND price <= ?")
        params.append(mp)

    sql = f"SELECT {pub_cols} FROM properties WHERE {' AND '.join(clauses)} ORDER BY is_featured DESC, id DESC"
    with get_conn() as conn:
        props = [dict(r) for r in conn.execute(sql, params).fetchall()]
        _attach_images(conn, props)

    return templates.TemplateResponse(
        request,
        "properties.html",
        _ctx(
            request,
            props=props,
            q=q,
            category=category,
            listing_type=listing_type,
            status=status,
            max_price=max_price,
        ),
    )


@app.get("/properties/{property_id}", response_class=HTMLResponse)
def property_detail(request: Request, property_id: int):
    pub_cols = get_public_property_columns()
    with get_conn() as conn:
        row = conn.execute(
            f"SELECT {pub_cols} FROM properties WHERE id = ? AND status != 'draft'",
            (property_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Property not found")
        prop = dict(row)
        _attach_images(conn, [prop])
    base_url = str(request.base_url).rstrip("/")
    share_msg = build_property_share_message(prop, base_url)
    enquiry_msg = (
        f"Namaskar Ajay Mhatre Sir, I am interested in:\n"
        f"{prop['title']} ({prop.get('village') or prop.get('taluka') or 'Amravati'}).\n"
        f"Please share more details / site visit time."
    )
    return templates.TemplateResponse(
        request,
        "property_detail.html",
        _ctx(
            request,
            prop=prop,
            share_msg=share_msg,
            enquiry_wa=wa_link(PUBLIC_PHONE_PRIMARY, enquiry_msg),
        ),
    )


@app.post("/properties/{property_id}/enquire")
def submit_enquiry(
    request: Request,
    property_id: int,
    customer_name: str = Form(...),
    customer_phone: str = Form(...),
    enquiry_type: str = Form("enquiry"),
    preferred_date: str = Form(""),
    message: str = Form(""),
):
    phone = normalize_phone(customer_phone)
    if not customer_name.strip() or len(phone) < 10:
        return RedirectResponse(
            url=f"/properties/{property_id}?msg=Please+enter+valid+name+and+10-digit+mobile+number&type=error",
            status_code=303,
        )
    if enquiry_type not in ("enquiry", "site_visit", "sell_request"):
        enquiry_type = "enquiry"
    user = read_session(request)
    with get_conn() as conn:
        exists = conn.execute("SELECT id FROM properties WHERE id = ? AND status != 'draft'", (property_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Property not found")
        conn.execute(
            """
            INSERT INTO enquiries (property_id, user_id, customer_name, customer_phone, enquiry_type, preferred_date, message)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                property_id,
                user["uid"] if user else None,
                customer_name.strip(),
                phone,
                enquiry_type,
                preferred_date.strip(),
                message.strip(),
            ),
        )
        conn.commit()
    return RedirectResponse(
        url=f"/properties/{property_id}?msg=Thank+you!+Your+request+has+been+sent+to+Ajay+Mhatre.&type=success",
        status_code=303,
    )


@app.get("/set-lang/{lang}")
def set_language(request: Request, lang: str, next: str = "/"):
    chosen = "mr" if lang == "mr" else "en"
    resp = RedirectResponse(url=_safe_next(next), status_code=303)
    resp.set_cookie("mhatre_lang", chosen, max_age=60 * 60 * 24 * 365, samesite="lax")
    return resp


@app.get("/health")
def health_check():
    return JSONResponse({"status": "ok", "app": BUSINESS_NAME})


@app.get("/api/public/properties")
def api_public_properties():
    """Public JSON feed strictly excluding private owner/deal/survey fields."""
    pub_cols = get_public_property_columns()
    with get_conn() as conn:
        props = [
            dict(r)
            for r in conn.execute(
                f"SELECT {pub_cols} FROM properties WHERE status != 'draft' ORDER BY is_featured DESC, id DESC"
            ).fetchall()
        ]
    return JSONResponse({"count": len(props), "properties": props})


# ============================================================
# AUTHENTICATION (Customers + Admins)
# ============================================================

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/"):
    return templates.TemplateResponse(request, "login.html", _ctx(request, next_url=_safe_next(next)))


@app.post("/login")
def login_submit(
    request: Request,
    phone: str = Form(...),
    password: str = Form(...),
    next_url: str = Form("/"),
):
    norm = normalize_phone(phone)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name, phone, password_hash, role, is_active FROM users WHERE phone = ?",
            (norm,),
        ).fetchone()
    if not row or not row["is_active"] or not verify_password(password, row["password_hash"]):
        return RedirectResponse(
            url=f"/login?next={_safe_next(next_url)}&msg=Invalid+mobile+number+or+password&type=error",
            status_code=303,
        )
    user = dict(row)
    token = create_session_token(user)
    dest = _safe_next(next_url)
    if dest == "/" and user["role"] in ("super_admin", "business_admin"):
        dest = "/admin"
    resp = RedirectResponse(url=dest, status_code=303)
    # If running behind HTTPS in production, set MHATRE_HTTPS_ONLY=1
    https_only = os.environ.get("MHATRE_HTTPS_ONLY", "").strip() == "1"
    resp.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=https_only,
    )
    return resp


@app.post("/register")
def register_submit(
    name: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
):
    norm = normalize_phone(phone)
    if not name.strip() or len(norm) != 10 or len(password) < 6:
        return RedirectResponse(
            url="/login?msg=Enter+name,+10-digit+mobile,+and+6%2B+char+password&type=error",
            status_code=303,
        )
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE phone = ?", (norm,)).fetchone()
        if existing:
            return RedirectResponse(
                url="/login?msg=Mobile+number+already+registered.+Please+login.&type=error",
                status_code=303,
            )
        cur = conn.execute(
            "INSERT INTO users (name, phone, password_hash, role) VALUES (?, ?, ?, 'customer')",
            (name.strip(), norm, hash_password(password)),
        )
        conn.commit()
        user = {"id": cur.lastrowid, "name": name.strip(), "phone": norm, "role": "customer"}
    resp = RedirectResponse(url="/my-enquiries?msg=Account+created+successfully!&type=success", status_code=303)
    https_only = os.environ.get("MHATRE_HTTPS_ONLY", "").strip() == "1"
    resp.set_cookie(
        SESSION_COOKIE,
        create_session_token(user),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=https_only,
    )
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse(url="/?msg=Logged+out&type=info", status_code=303)
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@app.get("/my-enquiries", response_class=HTMLResponse)
def my_enquiries(request: Request):
    user = _require_user(request)
    with get_conn() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT e.id, e.property_id, e.enquiry_type, e.preferred_date, e.message, e.status, e.created_at,
                       p.title AS property_title, p.village, p.taluka
                FROM enquiries e
                LEFT JOIN properties p ON p.id = e.property_id
                WHERE e.user_id = ? OR e.customer_phone = ?
                ORDER BY e.id DESC
                """,
                (user["uid"], user["phone"]),
            ).fetchall()
        ]
    return templates.TemplateResponse(request, "my_enquiries.html", _ctx(request, enquiries=rows))


# ============================================================
# ADMIN DASHBOARD (Shreyash & Ajay Mhatre ONLY)
# ============================================================

@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        prop_stats = {
            "total": conn.execute("SELECT COUNT(*) FROM properties").fetchone()[0],
            "available": conn.execute("SELECT COUNT(*) FROM properties WHERE status = 'available'").fetchone()[0],
            "pending": conn.execute("SELECT COUNT(*) FROM properties WHERE status = 'pending'").fetchone()[0],
            "sold": conn.execute("SELECT COUNT(*) FROM properties WHERE status IN ('sold', 'rented')").fetchone()[0],
            "farms": conn.execute("SELECT COUNT(*) FROM properties WHERE category = 'farm_land'").fetchone()[0],
            "farms_available": conn.execute(
                "SELECT COUNT(*) FROM properties WHERE category = 'farm_land' AND status IN ('available', 'pending')"
            ).fetchone()[0],
            "new_enquiries": conn.execute("SELECT COUNT(*) FROM enquiries WHERE status = 'new'").fetchone()[0],
        }
        deals, deal_totals = _deal_summary_rows(conn)
        pending_deals = [d for d in deals if d["total_pending"] > 0 or d["sub_pending"] > 0][:5]
        recent_enquiries = [
            dict(r)
            for r in conn.execute(
                """
                SELECT e.*, p.title AS property_title
                FROM enquiries e
                LEFT JOIN properties p ON p.id = e.property_id
                ORDER BY e.id DESC LIMIT 5
                """
            ).fetchall()
        ]
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        _ctx(
            request,
            prop_stats=prop_stats,
            deal_totals=deal_totals,
            pending_deals=pending_deals,
            recent_enquiries=recent_enquiries,
        ),
    )


@app.get("/admin/properties", response_class=HTMLResponse)
def admin_properties(request: Request, category: str = "", status: str = ""):
    _require_admin(request)
    clauses: list[str] = []
    params: list[Any] = []
    if category in CATEGORY_LABELS:
        clauses.append("category = ?")
        params.append(category)
    if status in STATUS_LABELS:
        clauses.append("status = ?")
        params.append(status)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        props = [dict(r) for r in conn.execute(f"SELECT * FROM properties {where} ORDER BY id DESC", params).fetchall()]
        _attach_images(conn, props)
    base_url = str(request.base_url).rstrip("/")
    for p in props:
        p["share_wa"] = wa_link("", build_property_share_message(p, base_url))
    return templates.TemplateResponse(
        request,
        "admin/properties.html",
        _ctx(request, props=props, category=category, status=status),
    )


@app.get("/admin/properties/new", response_class=HTMLResponse)
def admin_property_new(request: Request):
    _require_admin(request)
    return templates.TemplateResponse(request, "admin/property_form.html", _ctx(request, prop=None))


@app.get("/admin/properties/{property_id}/edit", response_class=HTMLResponse)
def admin_property_edit(request: Request, property_id: int):
    _require_admin(request)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM properties WHERE id = ?", (property_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Property not found")
        prop = dict(row)
        _attach_images(conn, [prop])
    return templates.TemplateResponse(request, "admin/property_form.html", _ctx(request, prop=prop))


@app.post("/admin/properties/save")
def admin_property_save(
    request: Request,
    property_id: str = Form(""),
    title: str = Form(...),
    category: str = Form("farm_land"),
    listing_type: str = Form("sale"),
    status: str = Form("available"),
    description: str = Form(""),
    price: str = Form(""),
    show_price_public: str = Form(""),
    area_value: str = Form(""),
    area_unit: str = Form("acre"),
    rooms: str = Form(""),
    district: str = Form("Amravati"),
    taluka: str = Form(""),
    village: str = Form(""),
    landmark: str = Form(""),
    land_type: str = Form(""),
    water_source: str = Form(""),
    road_access: str = Form(""),
    electricity: str = Form(""),
    is_featured: str = Form(""),
    owner_name_private: str = Form(""),
    owner_phone_private: str = Form(""),
    survey_no_private: str = Form(""),
    min_price_private: str = Form(""),
    private_notes: str = Form(""),
    images: list[UploadFile] = File(default=[]),
):
    _require_admin(request)
    if category not in CATEGORY_LABELS:
        category = "farm_land"
    if listing_type not in ("sale", "rent"):
        listing_type = "sale"
    if status not in STATUS_LABELS:
        status = "available"
    if area_unit not in UNIT_LABELS:
        area_unit = "sqft"

    vals = (
        title.strip(),
        category,
        listing_type,
        status,
        description.strip(),
        _parse_float(price),
        1 if show_price_public == "1" else 0,
        _parse_float(area_value),
        area_unit,
        rooms.strip(),
        district.strip() or "Amravati",
        taluka.strip(),
        village.strip(),
        landmark.strip(),
        land_type.strip(),
        water_source.strip(),
        road_access.strip(),
        electricity.strip(),
        1 if is_featured == "1" else 0,
        owner_name_private.strip(),
        normalize_phone(owner_phone_private) if owner_phone_private.strip() else "",
        survey_no_private.strip(),
        _parse_float(min_price_private),
        private_notes.strip(),
    )

    with get_conn() as conn:
        if property_id.strip().isdigit():
            pid = int(property_id)
            conn.execute(
                """
                UPDATE properties SET
                    title=?, category=?, listing_type=?, status=?, description=?, price=?, show_price_public=?,
                    area_value=?, area_unit=?, rooms=?, district=?, taluka=?, village=?, landmark=?,
                    land_type=?, water_source=?, road_access=?, electricity=?, is_featured=?,
                    owner_name_private=?, owner_phone_private=?, survey_no_private=?, min_price_private=?, private_notes=?,
                    updated_at=datetime('now','localtime')
                WHERE id=?
                """,
                vals + (pid,),
            )
            msg = "Property updated successfully"
        else:
            cur = conn.execute(
                """
                INSERT INTO properties (
                    title, category, listing_type, status, description, price, show_price_public,
                    area_value, area_unit, rooms, district, taluka, village, landmark,
                    land_type, water_source, road_access, electricity, is_featured,
                    owner_name_private, owner_phone_private, survey_no_private, min_price_private, private_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vals,
            )
            pid = int(cur.lastrowid)
            msg = "Property added successfully"
        if images:
            _save_uploaded_images(conn, pid, images)
        conn.commit()
    return RedirectResponse(url=f"/admin/properties?msg={msg.replace(' ', '+')}&type=success", status_code=303)


@app.post("/admin/properties/{property_id}/status")
def admin_property_quick_status(request: Request, property_id: int, status: str = Form(...)):
    _require_admin(request)
    if status in STATUS_LABELS:
        with get_conn() as conn:
            conn.execute(
                "UPDATE properties SET status=?, updated_at=datetime('now','localtime') WHERE id=?",
                (status, property_id),
            )
            conn.commit()
    return RedirectResponse(url="/admin/properties?msg=Status+updated&type=success", status_code=303)


@app.post("/admin/properties/{property_id}/delete")
def admin_property_delete(request: Request, property_id: int):
    _require_admin(request)
    with get_conn() as conn:
        imgs = conn.execute("SELECT filename FROM property_images WHERE property_id = ?", (property_id,)).fetchall()
        conn.execute("DELETE FROM properties WHERE id = ?", (property_id,))
        conn.commit()
    for img in imgs:
        p = UPLOAD_DIR / img["filename"]
        if p.exists():
            p.unlink()
    return RedirectResponse(url="/admin/properties?msg=Property+deleted&type=success", status_code=303)


@app.get("/admin/enquiries", response_class=HTMLResponse)
def admin_enquiries(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT e.*, p.title AS property_title
                FROM enquiries e
                LEFT JOIN properties p ON p.id = e.property_id
                ORDER BY e.id DESC
                """
            ).fetchall()
        ]
    for r in rows:
        reply = f"Namaskar {r['customer_name']}, thank you for contacting {BROKER_BRAND} regarding {r.get('property_title') or 'your property enquiry'}. How may I assist you?"
        r["reply_wa"] = wa_link(r["customer_phone"], reply)
    return templates.TemplateResponse(request, "admin/enquiries.html", _ctx(request, enquiries=rows))


@app.post("/admin/enquiries/{enquiry_id}/update")
def admin_enquiry_update(
    request: Request,
    enquiry_id: int,
    status: str = Form(...),
    admin_note: str = Form(""),
):
    _require_admin(request)
    if status not in ("new", "contacted", "visit_scheduled", "closed"):
        status = "contacted"
    with get_conn() as conn:
        conn.execute(
            "UPDATE enquiries SET status=?, admin_note=? WHERE id=?",
            (status, admin_note.strip(), enquiry_id),
        )
        conn.commit()
    return RedirectResponse(url="/admin/enquiries?msg=Enquiry+updated&type=success", status_code=303)


# ============================================================
# DEALS, COMMISSION %, PENDING BROKERAGE & SUB-BROKERS
# ============================================================

@app.get("/admin/deals", response_class=HTMLResponse)
def admin_deals(request: Request, status: str = "", filter: str = "all"):
    _require_admin(request)
    with get_conn() as conn:
        deals, totals = _deal_summary_rows(conn, status_filter=status)
    if filter == "pending":
        deals = [d for d in deals if d["total_pending"] > 0]
    elif filter == "sub_pending":
        deals = [d for d in deals if d["sub_pending"] > 0]
    elif filter == "historical":
        deals = [d for d in deals if d["is_historical"]]
    return templates.TemplateResponse(
        request,
        "admin/deals.html",
        _ctx(request, deals=deals, totals=totals, status=status, active_filter=filter),
    )


@app.get("/admin/deals/new", response_class=HTMLResponse)
def admin_deal_new(request: Request, property_id: str = ""):
    _require_admin(request)
    selected_prop = None
    with get_conn() as conn:
        props = [dict(r) for r in conn.execute("SELECT id, title, category, village, taluka, price, owner_name_private, owner_phone_private FROM properties ORDER BY id DESC").fetchall()]
        if property_id.isdigit():
            for p in props:
                if p["id"] == int(property_id):
                    selected_prop = p
                    break
    return templates.TemplateResponse(
        request,
        "admin/deal_form.html",
        _ctx(request, deal=None, props=props, selected_prop=selected_prop),
    )


@app.post("/admin/deals/save")
def admin_deal_save(
    request: Request,
    deal_id: str = Form(""),
    property_id: str = Form(""),
    deal_title: str = Form(...),
    category: str = Form("farm_land"),
    location: str = Form(""),
    deal_date: str = Form(""),
    deal_value: str = Form("0"),
    buyer_comm_pct: str = Form("0"),
    buyer_comm_flat: str = Form(""),
    seller_comm_pct: str = Form("0"),
    seller_comm_flat: str = Form(""),
    buyer_name: str = Form(""),
    buyer_phone: str = Form(""),
    seller_name: str = Form(""),
    seller_phone: str = Form(""),
    status: str = Form("token"),
    is_historical: str = Form(""),
    notes: str = Form(""),
):
    _require_admin(request)
    dv = _parse_float(deal_value, 0.0) or 0.0
    b_pct = _parse_float(buyer_comm_pct, 0.0) or 0.0
    b_flat = _parse_float(buyer_comm_flat)
    s_pct = _parse_float(seller_comm_pct, 0.0) or 0.0
    s_flat = _parse_float(seller_comm_flat)
    b_due, s_due, t_due = compute_commission(dv, b_pct, b_flat, s_pct, s_flat)
    pid = int(property_id) if property_id.strip().isdigit() else None
    ddate = deal_date.strip() or date.today().isoformat()
    if status not in DEAL_STATUS_LABELS:
        status = "token"

    vals = (
        pid,
        deal_title.strip(),
        category if category in CATEGORY_LABELS else "farm_land",
        location.strip(),
        ddate,
        dv,
        b_pct,
        b_flat,
        s_pct,
        s_flat,
        b_due,
        s_due,
        t_due,
        buyer_name.strip(),
        normalize_phone(buyer_phone) if buyer_phone.strip() else "",
        seller_name.strip(),
        normalize_phone(seller_phone) if seller_phone.strip() else "",
        status,
        1 if is_historical == "1" else 0,
        notes.strip(),
    )
    with get_conn() as conn:
        if deal_id.strip().isdigit():
            did = int(deal_id)
            conn.execute(
                """
                UPDATE deals SET
                    property_id=?, deal_title=?, category=?, location=?, deal_date=?, deal_value=?,
                    buyer_comm_pct=?, buyer_comm_flat=?, seller_comm_pct=?, seller_comm_flat=?,
                    buyer_due=?, seller_due=?, total_brokerage_due=?,
                    buyer_name=?, buyer_phone=?, seller_name=?, seller_phone=?,
                    status=?, is_historical=?, notes=?
                WHERE id=?
                """,
                vals + (did,),
            )
            msg = "Deal updated"
        else:
            cur = conn.execute(
                """
                INSERT INTO deals (
                    property_id, deal_title, category, location, deal_date, deal_value,
                    buyer_comm_pct, buyer_comm_flat, seller_comm_pct, seller_comm_flat,
                    buyer_due, seller_due, total_brokerage_due,
                    buyer_name, buyer_phone, seller_name, seller_phone,
                    status, is_historical, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                vals,
            )
            did = int(cur.lastrowid)
            msg = "Deal record saved"
        if pid and status in ("registered", "closed"):
            conn.execute(
                "UPDATE properties SET status='sold', updated_at=datetime('now','localtime') WHERE id=?",
                (pid,),
            )
        conn.commit()
    return RedirectResponse(url=f"/admin/deals/{did}?msg={msg.replace(' ', '+')}&type=success", status_code=303)


@app.get("/admin/deals/{deal_id}/edit", response_class=HTMLResponse)
def admin_deal_edit(request: Request, deal_id: int):
    _require_admin(request)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Deal not found")
        deal = dict(row)
        props = [dict(r) for r in conn.execute("SELECT id, title, category, village, taluka, price, owner_name_private, owner_phone_private FROM properties ORDER BY id DESC").fetchall()]
    return templates.TemplateResponse(
        request,
        "admin/deal_form.html",
        _ctx(request, deal=deal, props=props, selected_prop=None),
    )


@app.get("/admin/deals/{deal_id}", response_class=HTMLResponse)
def admin_deal_detail(request: Request, deal_id: int):
    _require_admin(request)
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Deal not found")
        deal = dict(row)
        payments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM brokerage_payments WHERE deal_id = ? ORDER BY paid_at DESC, id DESC",
                (deal_id,),
            ).fetchall()
        ]
        buyer_paid = sum(float(p["amount"]) for p in payments if p["payer_type"] == "buyer")
        seller_paid = sum(float(p["amount"]) for p in payments if p["payer_type"] == "seller")
        deal["buyer_paid"] = buyer_paid
        deal["seller_paid"] = seller_paid
        deal["buyer_pending"] = max(0.0, float(deal["buyer_due"]) - buyer_paid)
        deal["seller_pending"] = max(0.0, float(deal["seller_due"]) - seller_paid)
        deal["total_paid"] = buyer_paid + seller_paid
        deal["total_pending"] = max(0.0, float(deal["total_brokerage_due"]) - deal["total_paid"])

        linked_subs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT dsb.*, sb.name AS sub_name, sb.phone AS sub_phone, sb.area AS sub_area
                FROM deal_sub_brokers dsb
                JOIN sub_brokers sb ON sb.id = dsb.sub_broker_id
                WHERE dsb.deal_id = ?
                ORDER BY dsb.id DESC
                """,
                (deal_id,),
            ).fetchall()
        ]
        all_subs = [dict(r) for r in conn.execute("SELECT * FROM sub_brokers ORDER BY name ASC").fetchall()]

    buyer_wa = (
        wa_link(deal["buyer_phone"], build_pending_brokerage_message(deal, deal["buyer_name"] or "Sir/Madam", deal["buyer_pending"]))
        if deal["buyer_pending"] > 0
        else ""
    )
    seller_wa = (
        wa_link(deal["seller_phone"], build_pending_brokerage_message(deal, deal["seller_name"] or "Sir/Madam", deal["seller_pending"]))
        if deal["seller_pending"] > 0
        else ""
    )
    return templates.TemplateResponse(
        request,
        "admin/deal_detail.html",
        _ctx(
            request,
            deal=deal,
            payments=payments,
            linked_subs=linked_subs,
            all_subs=all_subs,
            buyer_wa=buyer_wa,
            seller_wa=seller_wa,
        ),
    )


@app.post("/admin/deals/{deal_id}/payment")
def admin_deal_add_payment(
    request: Request,
    deal_id: int,
    payer_type: str = Form(...),
    amount: str = Form(...),
    mode: str = Form("cash"),
    paid_at: str = Form(""),
    note: str = Form(""),
):
    _require_admin(request)
    amt = _parse_float(amount, 0.0) or 0.0
    if amt <= 0 or payer_type not in ("buyer", "seller"):
        return RedirectResponse(url=f"/admin/deals/{deal_id}?msg=Enter+valid+amount&type=error", status_code=303)
    if mode not in PAYMENT_MODE_LABELS:
        mode = "cash"
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO brokerage_payments (deal_id, payer_type, amount, mode, paid_at, note) VALUES (?, ?, ?, ?, ?, ?)",
            (deal_id, payer_type, amt, mode, paid_at.strip() or date.today().isoformat(), note.strip()),
        )
        conn.commit()
    return RedirectResponse(url=f"/admin/deals/{deal_id}?msg=Payment+recorded&type=success", status_code=303)


@app.post("/admin/deals/{deal_id}/sub-broker")
def admin_deal_add_sub_broker(
    request: Request,
    deal_id: int,
    sub_broker_id: int = Form(...),
    split_pct: str = Form("0"),
    flat_amount: str = Form(""),
    amount_paid: str = Form("0"),
    notes: str = Form(""),
):
    _require_admin(request)
    pct = _parse_float(split_pct, 0.0) or 0.0
    flat = _parse_float(flat_amount)
    paid = _parse_float(amount_paid, 0.0) or 0.0
    with get_conn() as conn:
        deal = conn.execute("SELECT total_brokerage_due FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not deal:
            raise HTTPException(status_code=404, detail="Deal not found")
        due = float(flat) if flat is not None else round(float(deal["total_brokerage_due"]) * pct / 100.0, 2)
        conn.execute(
            """
            INSERT INTO deal_sub_brokers (deal_id, sub_broker_id, split_pct, flat_amount, amount_due, amount_paid, paid_at, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (deal_id, sub_broker_id, pct, flat, due, paid, date.today().isoformat() if paid > 0 else "", notes.strip()),
        )
        conn.commit()
    return RedirectResponse(url=f"/admin/deals/{deal_id}?msg=Sub-broker+linked+to+deal&type=success", status_code=303)


@app.post("/admin/deal-sub/{dsb_id}/pay")
def admin_sub_broker_payout(
    request: Request,
    dsb_id: int,
    add_amount: str = Form(...),
    deal_id: int = Form(...),
):
    _require_admin(request)
    add_amt = _parse_float(add_amount, 0.0) or 0.0
    if add_amt > 0:
        with get_conn() as conn:
            conn.execute(
                "UPDATE deal_sub_brokers SET amount_paid = amount_paid + ?, paid_at = ? WHERE id = ?",
                (add_amt, date.today().isoformat(), dsb_id),
            )
            conn.commit()
    return RedirectResponse(url=f"/admin/deals/{deal_id}?msg=Sub-broker+payout+updated&type=success", status_code=303)


@app.get("/admin/sub-brokers", response_class=HTMLResponse)
def admin_sub_brokers(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        subs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT sb.*,
                       COUNT(dsb.id) AS deal_count,
                       COALESCE(SUM(dsb.amount_due), 0) AS total_due,
                       COALESCE(SUM(dsb.amount_paid), 0) AS total_paid
                FROM sub_brokers sb
                LEFT JOIN deal_sub_brokers dsb ON dsb.sub_broker_id = sb.id
                GROUP BY sb.id
                ORDER BY sb.name ASC
                """
            ).fetchall()
        ]
    for s in subs:
        s["total_pending"] = max(0.0, float(s["total_due"]) - float(s["total_paid"]))
    return templates.TemplateResponse(request, "admin/sub_brokers.html", _ctx(request, subs=subs))


@app.post("/admin/sub-brokers/add")
def admin_sub_broker_add(
    request: Request,
    name: str = Form(...),
    phone: str = Form(...),
    area: str = Form(""),
    default_split_pct: str = Form("0"),
    notes: str = Form(""),
):
    _require_admin(request)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sub_brokers (name, phone, area, default_split_pct, notes) VALUES (?, ?, ?, ?, ?)",
            (name.strip(), normalize_phone(phone), area.strip(), _parse_float(default_split_pct, 0.0) or 0.0, notes.strip()),
        )
        conn.commit()
    return RedirectResponse(url="/admin/sub-brokers?msg=Sub-broker+added&type=success", status_code=303)


# ============================================================
# MESSAGING & WHATSAPP SHARE LOG
# ============================================================

@app.get("/admin/messages", response_class=HTMLResponse)
def admin_messages(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        logs = [dict(r) for r in conn.execute("SELECT * FROM message_logs ORDER BY id DESC LIMIT 40").fetchall()]
        props = [dict(r) for r in conn.execute("SELECT id, title, village, taluka, category, listing_type, price, show_price_public, area_value, area_unit, water_source, road_access FROM properties ORDER BY id DESC LIMIT 30").fetchall()]
    base_url = str(request.base_url).rstrip("/")
    for p in props:
        p["share_text"] = build_property_share_message(p, base_url)
    return templates.TemplateResponse(request, "admin/messages.html", _ctx(request, logs=logs, props=props))


@app.post("/admin/messages/send")
def admin_message_log_and_open(
    request: Request,
    recipient_name: str = Form(...),
    recipient_phone: str = Form(...),
    template_type: str = Form("general"),
    message_text: str = Form(...),
):
    user = _require_admin(request)
    phone = normalize_phone(recipient_phone)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO message_logs (recipient_name, recipient_phone, template_type, message_text, sent_by) VALUES (?, ?, ?, ?, ?)",
            (recipient_name.strip(), phone, template_type, message_text.strip(), user["name"]),
        )
        conn.commit()
    # Open WhatsApp directly with pre-filled text
    return RedirectResponse(url=wa_link(phone, message_text.strip()), status_code=303)


# ============================================================
# LOCAL & GOOGLE DRIVE BACKUP + PASSWORD CHANGE
# ============================================================

@app.get("/admin/backup", response_class=HTMLResponse)
def admin_backup_page(request: Request):
    _require_admin(request)
    backups = sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)[:10] if BACKUP_DIR.exists() else []
    backup_list = [{"name": b.name, "size_kb": round(b.stat().st_size / 1024, 1)} for b in backups]
    return templates.TemplateResponse(request, "admin/backup.html", _ctx(request, backups=backup_list))


@app.get("/admin/backup/download-db")
def admin_backup_download_db(request: Request):
    _require_admin(request)
    path = create_backup_file()
    return FileResponse(path, filename=path.name, media_type="application/octet-stream")


@app.get("/admin/backup/export-deals-csv")
def admin_export_deals_csv(request: Request):
    _require_admin(request)
    with get_conn() as conn:
        deals, _ = _deal_summary_rows(conn)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Deal ID", "Date", "Title", "Category", "Location", "Status", "Deal Value (INR)",
        "Buyer Name", "Buyer %", "Buyer Due", "Buyer Paid", "Buyer Pending",
        "Seller Name", "Seller %", "Seller Due", "Seller Paid", "Seller Pending",
        "Total Brokerage Due", "Total Paid", "Total Pending", "Sub-Broker Due", "Sub-Broker Pending",
    ])
    for d in deals:
        writer.writerow([
            d["id"], d["deal_date"], d["deal_title"], d["category"], d["location"], d["status"], d["deal_value"],
            d["buyer_name"], d["buyer_comm_pct"], d["buyer_due"], d["buyer_paid"], d["buyer_pending"],
            d["seller_name"], d["seller_comm_pct"], d["seller_due"], d["seller_paid"], d["seller_pending"],
            d["total_brokerage_due"], d["total_paid"], d["total_pending"], d["sub_due"], d["sub_pending"],
        ])
    buf.seek(0)
    filename = f"mhatre_deals_ledger_{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/admin/backup/restore-db")
def admin_backup_restore_db(request: Request, db_file: UploadFile = File(...)):
    _require_admin(request)
    if not db_file.filename or not db_file.filename.endswith(".db"):
        return RedirectResponse(url="/admin/backup?msg=Please+upload+a+valid+.db+backup+file&type=error", status_code=303)
    raw = db_file.file.read()
    if len(raw) < 100 or not raw.startswith(b"SQLite format 3\x00"):
        return RedirectResponse(url="/admin/backup?msg=Invalid+SQLite+database+file&type=error", status_code=303)
    # Validate required tables before replacing the live DB
    ensure_dirs()
    tmp_path = BACKUP_DIR / f"_restore_check_{uuid.uuid4().hex[:8]}.db"
    tmp_path.write_bytes(raw)
    try:
        chk = sqlite3.connect(str(tmp_path))
        tables = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        chk.close()
        required = {"users", "properties", "deals", "sub_brokers"}
        if not required.issubset(tables):
            tmp_path.unlink(missing_ok=True)
            return RedirectResponse(url="/admin/backup?msg=Backup+file+is+missing+required+tables&type=error", status_code=303)
        # Always save a safety snapshot before restoring
        create_backup_file()
        from app.config import DB_PATH
        src = sqlite3.connect(str(tmp_path))
        dst = sqlite3.connect(str(DB_PATH))
        src.backup(dst)
        dst.close()
        src.close()
    finally:
        tmp_path.unlink(missing_ok=True)
    return RedirectResponse(url="/admin/backup?msg=Database+restored+successfully!+Safety+backup+saved.&type=success", status_code=303)


@app.post("/admin/backup/clear-data")
def admin_clear_demo_data(request: Request, confirm_text: str = Form("")):
    _require_admin(request)
    if confirm_text.strip().upper() != "CLEAR":
        return RedirectResponse(url="/admin/backup?msg=Type+CLEAR+to+confirm+wiping+records&type=error", status_code=303)
    # Safety backup first so nothing is ever lost by accident
    create_backup_file()
    with get_conn() as conn:
        for table in ("message_logs", "deal_sub_brokers", "brokerage_payments", "deals", "enquiries", "property_images", "properties", "sub_brokers"):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
    return RedirectResponse(url="/admin/backup?msg=All+demo/business+records+cleared.+Admin+logins+kept.+Safety+backup+saved.&type=success", status_code=303)


@app.post("/admin/account/password")
def admin_change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
):
    user = _require_admin(request)
    if len(new_password) < 6:
        return RedirectResponse(url="/admin/backup?msg=New+password+must+be+at+least+6+characters&type=error", status_code=303)
    with get_conn() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user["uid"],)).fetchone()
        if not row or not verify_password(current_password, row["password_hash"]):
            return RedirectResponse(url="/admin/backup?msg=Current+password+is+incorrect&type=error", status_code=303)
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), user["uid"]))
        conn.commit()
    return RedirectResponse(url="/admin/backup?msg=Password+changed+successfully!&type=success", status_code=303)
