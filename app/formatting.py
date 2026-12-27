from __future__ import annotations

import urllib.parse
from typing import Any

from app.config import (
    BROKER_BRAND,
    CATEGORY_LABELS,
    PUBLIC_PHONE_PRIMARY,
    PUBLIC_PHONE_SECONDARY,
    UNIT_LABELS,
)


def format_inr(amount: float | int | None) -> str:
    if amount is None:
        return "Price on Request"
    val = round(float(amount))
    sign = "-" if val < 0 else ""
    s = str(abs(val))
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.insert(0, rest)
    return f"{sign}₹{','.join(groups)},{last3}"


def format_inr_short(amount: float | int | None) -> str:
    if amount is None:
        return "On Request"
    val = float(amount)
    if abs(val) >= 1_00_00_000:
        return f"₹{val / 1_00_00_000:.2f} Cr"
    if abs(val) >= 1_00_000:
        return f"₹{val / 1_00_000:.2f} Lakh"
    return format_inr(val)


def format_area(value: float | int | None, unit: str | None) -> str:
    if value is None:
        return "—"
    num = float(value)
    txt = f"{int(num)}" if num.is_integer() else f"{num:.2f}".rstrip("0").rstrip(".")
    return f"{txt} {UNIT_LABELS.get(unit or '', unit or '')}".strip()


def wa_link(phone: str | None, message: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if not digits:
        digits = "91" + PUBLIC_PHONE_PRIMARY
    encoded = urllib.parse.quote(message)
    return f"https://wa.me/{digits}?text={encoded}"


def build_property_share_message(prop: dict[str, Any], base_url: str = "") -> str:
    cat = CATEGORY_LABELS.get(prop.get("category", ""), "Property")
    listing = "Rent" if prop.get("listing_type") == "rent" else "Sale"
    price = (
        format_inr_short(prop.get("price"))
        if prop.get("show_price_public") and prop.get("price") is not None
        else "Price on Request"
    )
    loc_parts = [p for p in [prop.get("village"), prop.get("taluka"), prop.get("district")] if p]
    location = ", ".join(loc_parts) or "Amravati Region"
    area = format_area(prop.get("area_value"), prop.get("area_unit"))
    link = f"{base_url.rstrip('/')}/properties/{prop['id']}" if base_url else ""
    lines = [
        f"🏡 *{prop.get('title', '')}*",
        f"📌 {cat} for {listing}",
        f"📍 Location: {location}",
        f"📐 Area: {area}",
        f"💰 Price: {price}",
    ]
    if prop.get("water_source"):
        lines.append(f"💧 Water: {prop['water_source']}")
    if prop.get("road_access"):
        lines.append(f"🛣 Road: {prop['road_access']}")
    if link:
        lines.append(f"🔗 Details: {link}")
    lines.append("")
    lines.append(f"— {BROKER_BRAND}")
    lines.append(f"📞 {PUBLIC_PHONE_PRIMARY} / {PUBLIC_PHONE_SECONDARY}")
    return "\n".join(lines)


def build_pending_brokerage_message(deal: dict[str, Any], party_name: str, pending_amount: float) -> str:
    return (
        f"Namaskar {party_name},\n"
        f"Gentle reminder regarding pending brokerage for *{deal.get('deal_title', 'Property Deal')}*.\n"
        f"Pending Balance: *{format_inr(pending_amount)}*\n"
        f"Kindly let us know a convenient time to settle this. Thank you!\n\n"
        f"— {BROKER_BRAND}\n"
        f"📞 {PUBLIC_PHONE_PRIMARY} / {PUBLIC_PHONE_SECONDARY}"
    )
