# Mhatre Property Connect — Complete Project Handoff & Context

> **Purpose:** This document captures the entire vision, business requirements, architecture, implemented features, privacy rules, design system, and exact current status of **Mhatre Property Connect**. Even if previous AI chats are deleted, reading this file + inspecting the repo gives full continuity to pick up right where we left off.

**GitHub Repository:** https://github.com/Shreyashmhatre/AM (branch: `main`)  
**Last Updated:** 2026-12-27

---

## 1. Business Overview & People

- **Project Name:** Mhatre Property Connect
- **Business Identity / Sub-brand:** Ajay Mhatre · Real Estate Broker (*AM* monogram)
- **Tagline:** *Trusted Deals · Genuine Guidance* | *Buy | Sell | Rent — Everything Under One Roof*
- **Region:** Amravati region, Maharashtra, India (including Dhamangaon Railway, Dhakulgaon, Chandur Railway, Badnera, Amravati city, and nearby towns/villages)
- **Core Focus:** All property types, with a **strong emphasis on Agricultural Land & Farms** (plots, flats, bungalows, shops, rentals also supported).
- **Budget Constraint:** Strictly **₹0 / Free-first**. Do not introduce paid plans, paid disks, or paid APIs without explicit user approval.

### Team & Admin Accounts (Phones Only — Never Commit Passwords)
| Name | Role | Mobile No. | Publicly Shown on Website? |
|---|---|---|---|
| **Shreyash Mhatre** | `super_admin` (Technical Lead / Developer) | `8080072849` | No (admin login only) |
| **Ajay Mhatre (Papa)** | `business_admin` (Owner / Broker) | `9403865435` | Yes (official business contact) |
| **Ajay Mhatre (Office)** | `business_admin` (Owner / Broker) | `9284336130` | Yes (official business contact) |

> **Security Rule:** Passwords are NEVER committed to Git or hardcoded in source code. On first run, the app reads `MHATRE_ADMIN_PASSWORD` from the environment or generates a random password saved to `data/.initial_admin_pass` (gitignored). Passwords are stored hashed with `hashlib.scrypt` + random per-user salt.

---

## 2. Branding & Design System

### Existing Logo Assets (Committed in Repo)
- `Screenshot From 2026-12-27 18-21-58.png` — Original clean AM business card screenshot (with faded WhatsApp background)
- `Gemini_Generated_Image.png` — Diwali festive greeting graphic (seasonal reference only)
- **Cropped production assets (`static/branding/`):**
  - `am-card.png` (`636×636`) — Clean cropped AM business card used in the hero section
  - `am-monogram.png` — Transparent AM monogram used in the navbar & login page
  - `icon-192.png` & `icon-512.png` — Square PWA icons on warm cream background (`#F5F1E5`)

### Editorial Heritage Luxury Palette (`static/css/app.css`)
- **Background:** Warm Champagne Ivory `#F6F2E8`
- **Surface:** `#FFFDF9` / Soft Ivory `#FAF6ED`
- **Primary Ink:** Obsidian Espresso `#141311`
- **Accent Gold:** Brushed Antique Gold `#94712B` → `#C5A054`
- **Status Colors:** Green `#165F3C`, Amber `#8F5309`, Red `#992626`
- **Typography:** Editorial serif headings (`Iowan Old Style`, `Palatino`, `Georgia`) + clean system sans-serif body.
- **Zero external CSS/font CDN dependency** — loads fast offline and on slow rural mobile networks.
- **Admin UI:** Luxury dark-and-gold sidebar on desktop + big-button fixed bottom navigation bar on mobile (`Home`, `Props`, `Deals`, `Pending`, `Msg`) designed for easy daily use by Ajay Mhatre (Papa).

---

## 3. Technology Stack & Repo Structure

**Why Python FastAPI + SQLite (instead of Node.js / Next.js / Prisma)?**
- Node.js was **not** installed on the development laptop; Python 3.14, `pip3`, `venv`, `sqlite3`, and `Pillow` were available.
- **Important note:** This project has **NO connection** to the user's unrelated `prism-app`.
- Single portable SQLite file (`data/mhatre.db`) requires zero Docker or heavy server setup and can be downloaded/backed up straight to **Google Drive**.
- Built as a **Progressive Web App (PWA)** (`static/manifest.json` + `static/sw.js` + `beforeinstallprompt` button) so one codebase serves both the public website and an installable Android/desktop app.

```text
app/
  __init__.py
  config.py          # Business constants, categories, area units, secret key file handling
  security.py        # scrypt password hashing, signed HTTP-only cookies, RBAC, phone normalization
  database.py        # SQLite schema, WAL mode, commission engine, demo seed, online backup API
  formatting.py      # Indian currency (₹ / Lakh / Cr), area units, WhatsApp message builders
  main.py            # FastAPI routes: public site, auth, admin dashboard, deals, ledger, sub-brokers, backups, i18n
static/
  branding/          # Cropped AM card, monogram, PWA icons (192, 512)
  css/app.css        # Full editorial heritage luxury responsive design system
  uploads/           # Uploaded property photos (gitignored except .gitkeep)
  manifest.json      # PWA manifest
  sw.js              # Minimal service worker for installability
templates/
  base.html, index.html, properties.html, property_detail.html, login.html, my_enquiries.html
  admin/
    base_admin.html, dashboard.html, properties.html, property_form.html, enquiries.html,
    deals.html, deal_detail.html, deal_form.html, sub_brokers.html, messages.html, backup.html
data/                # Local runtime only (GITIGNORED): mhatre.db, .session_secret, .initial_admin_pass
backups/             # Local DB snapshots (GITIGNORED)
run.sh               # One-command local launcher (http://localhost:8000)
backup.sh            # Safe SQLite online backup script (keeps latest 30 snapshots)
Dockerfile           # Production container image
docker-compose.yml   # Local/VPS Docker setup
render.yaml          # Render Free tier blueprint (plan: free, $0/month, no paid disk)
requirements.txt     # fastapi, uvicorn, jinja2, python-multipart, itsdangerous, pillow
```

---

## 4. Database Schema (`data/mhatre.db` — SQLite)

1. **`users`** — `id`, `name`, `phone` (unique), `password_hash`, `role` (`super_admin | business_admin | customer`), `is_active`, `created_at`
2. **`properties`** —
   - Public columns (explicitly allow-listed in `get_public_property_columns()`): `id`, `title`, `category` (`farm_land | plot | flat | bungalow | shop | rental`), `listing_type` (`sale | rent`), `status` (`draft | available | pending | sold | rented`), `description`, `price`, `show_price_public`, `area_value`, `area_unit` (`acre | guntha | hectare | sqft | sqm`), `rooms`, `district`, `taluka`, `village`, `landmark`, `land_type`, `water_source`, `road_access`, `electricity`, `is_featured`, `created_at`, `updated_at`
   - **Strictly Admin-Only private columns:** `owner_name_private`, `owner_phone_private`, `survey_no_private`, `min_price_private`, `private_notes`
3. **`property_images`** — multi-photo support (`property_id`, `filename`, `is_primary`)
4. **`enquiries`** — customer enquiries & site-visit requests (`enquiry | site_visit | sell_request`, `status`: `new | contacted | visit_scheduled | closed`, `admin_note`)
5. **`sub_brokers`** — associate broker directory (`name`, `phone`, `area`, `default_split_pct`, `notes`)
6. **`deals`** — previous/historical & active deal records (`property_id` nullable for old deals, `deal_title`, `deal_value`, `buyer_comm_pct`, `buyer_comm_flat`, `seller_comm_pct`, `seller_comm_flat`, auto-computed `buyer_due`, `seller_due`, `total_brokerage_due`, private buyer/seller name & phone, `status`: `token | agreement | registered | closed`, `is_historical`, `notes`)
7. **`brokerage_payments`** — partial/full payments (`deal_id`, `payer_type`: `buyer | seller`, `amount`, `mode`: `cash | upi | bank`, `paid_at`, `note`)
8. **`deal_sub_brokers`** — links sub-brokers to deals (`split_pct`, `flat_amount`, `amount_due`, `amount_paid`, `paid_at`, `notes`)
9. **`message_logs`** — log of WhatsApp messages/property shares (`recipient_name`, `recipient_phone`, `template_type`, `message_text`, `sent_by`, `created_at`)

---

## 5. Strict Privacy & Access Control Matrix

| Data / Action | Public Visitor | Logged-in Customer | Admin (Shreyash & Ajay Mhatre) |
|---|:---:|:---:|:---:|
| Approved listings (`available`, `pending`, `sold`, `rented`) | Yes | Yes | Yes |
| `draft` listings | No | No | Yes |
| Asking price (when `show_price_public = 1`) | Yes | Yes | Yes |
| Own enquiry / site-visit status (`/my-enquiries`) | No | Yes | Yes |
| Owner private name, phone, Survey/Gat No., internal notes | **No** | **No** | Yes |
| Previous deal records & buyer/seller info | **No** | **No** | Yes |
| Commission `%`, flat fees, pending brokerage & payments | **No** | **No** | Yes |
| Sub-broker directory, split `%`, pending payouts | **No** | **No** | Yes |
| Admin backup, restore, clear data, password change | **No** | **No** | Yes |

- Public JSON feed (`/api/public/properties`) explicitly queries only `get_public_property_columns()` and excludes `draft`.
- Unauthenticated access to any `/admin/*` route redirects (`303`) to `/login`.
- Session cookie uses `httponly=True`, `samesite="lax"`, and `secure=True` when `MHATRE_HTTPS_ONLY=1`.
- Image uploads validate file extension (`.jpg/.jpeg/.png/.webp`), max size (5 MB), PIL integrity verification, and safe UUID filenames.

---

## 6. Implemented Features (All Verified Working)

### Public Website & Customer Flows
- `/` — Editorial homepage with AM card showcase, Farms & Land spotlight, category grid, featured listings, and WhatsApp CTA.
- `/properties` — Search & filter by keyword/location, category, availability (`active` / `sold` / `all`), and max budget.
- `/properties/{id}` — Full property detail page, multi-photo gallery, land/farm specs, direct Call & WhatsApp buttons, enquiry / site-visit request form.
- `/login` — Login for both customers & admins + free customer registration.
- `/my-enquiries` — Customer status tracker for their own submitted requests.
- `/set-lang/{en|mr}` — Marathi / English language toggle (`mhatre_lang` cookie) covering main navbar, hero, categories, and admin sidebar labels.
- `/health` — Health check JSON endpoint for cloud hosting.
- **PWA Install Button** — `beforeinstallprompt` button in navbar (`📲 Install App`) works over HTTPS.

### Private Admin Panel (`/admin`)
- `/admin` — Dashboard KPIs: Active, Pending, Sold, **Farms & Land** count, Brokerage Earned vs. Due, **Pending Brokerage**, Sub-Broker Payouts Due, latest enquiries, quick actions.
- `/admin/properties` — List, filter, quick status dropdown, edit, delete, upload multiple photos, mark featured, toggle public price visibility, private owner/survey fields, one-tap WhatsApp share, shortcut to create Deal.
- `/admin/enquiries` — Update status, add internal notes, one-tap Call & WhatsApp reply.
- `/admin/deals` — Full deal ledger with filters (`All`, `Pending Brokerage`, `Sub-Broker Pending`, `Old / Previous Deals`) + CSV export.
- `/admin/deals/new` & `/admin/deals/{id}/edit` — Record/edit new or historical deals with live JS buyer/seller `%` or flat `₹` brokerage preview.
- `/admin/deals/{id}` — Complete deal ledger: buyer/seller due/paid/pending cards, one-tap WhatsApp payment reminder, record partial payments (Cash/UPI/Bank), link sub-brokers & record payouts.
- `/admin/sub-brokers` — Associate broker directory with deal counts, total due, total paid, and pending payout summary.
- `/admin/messages` — Pre-filled WhatsApp property share templates + message log (zero API cost via `wa.me` deep links).
- `/admin/backup` — Download `.db` snapshot, export `.csv` deals ledger, **Restore `.db`** (with SQLite header/table validation + automatic safety snapshot before restoring), **Clear Demo / Sample Data** (requires typing `CLEAR`, keeps admin logins, auto-saves safety snapshot first), and **Change Admin Password**.

---

## 7. Current Status & How It Runs

### Verified Test Coverage
All of the following have been verified via automated `TestClient` checks:
- Public routes & static branding assets load with `HTTP 200`.
- `/api/public/properties` leaks zero private fields and hides `draft` listings.
- Unauthenticated `/admin/*` requests redirect to `/login`.
- Admin login works for `8080072849` and `9403865435`; all admin pages return `200`.
- Commission `%` math, CSV export, customer enquiry submission, Marathi/English toggle, DB download, Clear Demo Data (`CLEAR` confirmation + safety snapshot), DB Restore (and rejection of invalid files), Edit Deal, `/health`, and `./backup.sh` all passed.

### Current Hosting Reality (Honest Status)
- **Currently running locally on Shreyash's laptop** via `./run.sh` (`http://localhost:8000`).
- **GitHub repo:** Pushed cleanly to https://github.com/Shreyashmhatre/AM (`main`).
- **Render deployment:** `render.yaml` is set to `plan: free` (**$0/month**, no paid disk). Deployment was **paused** during Render onboarding (signup survey + GitHub account authorization were pending) when the user asked not to spend money and decided to save everything in the repo first.
- **Important caveat for Render Free:** Because Render Free has an ephemeral filesystem, SQLite `data/mhatre.db` would reset on redeploys unless backed up/restored OR upgraded to a **free cloud PostgreSQL database** (Neon Free / Supabase Free).

---

## 8. Recommended Next Steps (Pick Up From Here)

1. **Always-On 24/7 Free Website (No Laptop Needed, ₹0/month):**
   - Update `app/database.py` to support **PostgreSQL via `DATABASE_URL`** (Neon Free or Supabase Free, 500 MB free forever) while keeping local SQLite as the fallback for laptop development.
   - Connect `Shreyashmhatre/AM` on Render Free (`render.yaml`) with `DATABASE_URL`, `MHATRE_HTTPS_ONLY=1`, and `MHATRE_ADMIN_PASSWORD`.
   - Note: For permanent property photos in cloud hosting, optionally add free-tier object storage (e.g., Cloudflare R2 / Cloudinary free tier).
2. **Real Business Data Onboarding:**
   - Change the initial local admin password under **Admin → Backup & Security** and delete `data/.initial_admin_pass`.
   - Click **Clear Demo Data** (`CLEAR`) when ready and enter Ajay Mhatre's real farms, plots, properties, past deals, pending brokerage, and sub-brokers.
3. **Future Enhancements (After Live Launch):**
   - Expand Marathi (and optional Hindi) translations across all forms, tables, and detail pages.
   - Google Maps location pin / link field on properties.
   - Property owner self-submission portal (with admin approval workflow).
   - Automated daily backup sync to Google Drive.
   - Custom domain (e.g., `mhatrepropertyconnect.in`).

---

## 9. Quick Commands

```bash
# Run locally
cd /home/shreyash-mhatre/Documents/AM
./run.sh

# Take a safe dated SQLite backup (keeps latest 30 in backups/)
./backup.sh

# Push changes using the Shreyashmhatre GitHub account
gh auth switch -h github.com -u Shreyashmhatre
git -c credential.helper='!gh auth git-credential' push origin main
gh auth switch -h github.com -u shreyashfintel
```
