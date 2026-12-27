# Mhatre Property Connect

> **Full Project Context & Handoff:** See [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md) for the complete architecture, database schema, privacy matrix, verified features, and roadmap.

All-in-one website, installable mobile/desktop app (PWA), and private business management system for **Ajay Mhatre Real Estate Broker** (Amravati region, Maharashtra).

## Why This Stack?
- **Python FastAPI + built-in SQLite (`data/mhatre.db`)** — no Node.js, no Docker, no heavy database server required.
- **Single portable database file** — easy to store on your laptop and back up directly to **Google Drive** from **Admin → Backup & Security**.
- **Website + Installable App (PWA)** — works in any browser and can be installed on Android/desktop home screens.
- **Strict privacy** — customers only see approved public listings. Owner phone numbers, survey/gat numbers, previous deals, commission %, pending brokerage, and sub-broker payouts are **strictly admin-only**.

## Quick Start

```bash
chmod +x run.sh
./run.sh
```

Then open:
- **Public Website:** `http://localhost:8000`
- **Admin Login:** `http://localhost:8000/login`

On the very first run, the app prints your initial admin password and saves it to `data/.initial_admin_pass` (gitignored). Log in and change it under **Admin → Backup & Security**.

**Configured Admin Mobile Numbers:**
- **Shreyash Mhatre** (Super Admin): `8080072849`
- **Ajay Mhatre** (Business Admin): `9403865435`, `9284336130`

## Key Features Built
1. **Public Website (AM charcoal / gold / cream branding):** Home page with Land & Farms spotlight, search & filters, property details, photo gallery, enquiry / site visit request form, WhatsApp & Call CTAs, customer enquiry status tracker.
2. **Admin Properties:** Add/edit/delete listings, dedicated **Agricultural Land & Farm** fields (acre/guntha/hectare, water source, road access, electricity), multi-photo upload validation, private owner/survey fields hidden from customers, one-tap WhatsApp property sharing.
3. **Previous Deal Records & Commission % Engine:** Record new or old historical deals, set buyer & seller commission `%` (or flat ₹), auto-calculate brokerage due.
4. **Pending Brokerage & Payment Ledger:** Log partial/full payments (Cash / UPI / Bank), view pending balance per party & overall, one-tap WhatsApp payment reminders.
5. **Sub-Brokers Management:** Directory of associate brokers, default split %, link to deals, track paid vs. pending payouts.
6. **WhatsApp Messaging & Log:** One-tap property sharing & custom message logging.
7. **Local & Google Drive Backup:** One-click download of SQLite `.db` snapshot and `.csv` ledger export.

## Going Live on a Real Public Website (HTTPS + Installable App)

Because the app includes `Dockerfile`, `docker-compose.yml`, and `render.yaml`, you can deploy it live to the internet so Papa and customers can open it from **anywhere on 4G/5G** (no laptop or same Wi-Fi needed) and use the built-in **📲 Install App** button:

1. Push `/home/shreyash-mhatre/Documents/AM` to a **private** GitHub repository.
2. Connect that repo to **Render** (uses `render.yaml` automatically with a persistent `/data` disk for your SQLite database) **or** any VPS using `docker compose up -d --build`.
3. Set `MHATRE_ADMIN_PASSWORD` and `MHATRE_HTTPS_ONLY=1` in the host's environment variables (Render generates `MHATRE_SECRET_KEY` automatically).
4. Optional: Point your own custom domain (e.g., `mhatrepropertyconnect.in`) — HTTPS is issued automatically, enabling full Android/Chrome PWA app installation.
