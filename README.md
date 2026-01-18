# Prayer Booking Telegram Bot (Python + aiogram + FastAPI webhook + Postgres + O365)

This repo is a runnable skeleton matching your spec:
- Register (name/phone/email) and login by Telegram ID
- Each user has a dedicated room name: `prayer_room_{users.id}`
- Booking: max **1 booking within the next 24 hours** (fixed 1-hour booking)
- Cancel / Reschedule booking
- Clock-in / Clock-out (flexible duration within booking window)
- Manager: list rooms (users) and export report (CSV)
- Office 365: sync booking to **1 shared calendar** via Microsoft Graph

## 1) Local run (Docker)

1. Copy env:

```bash
cp .env.example .env
```

2. Edit `.env`:
- `BOT_TOKEN` from BotFather
- `BASE_URL` can be anything for local dev (Telegram webhook will not reach your machine unless you tunnel)
- O365 vars (optional for local testing — you can leave dummy values and accept sync failures)

3. Start:

```bash
docker compose up --build
```

This will:
- start Postgres
- run `alembic upgrade head`
- run the FastAPI webhook server on `http://localhost:10000`

Health check:
- `GET http://localhost:10000/healthz`

### Local webhook testing
Telegram requires a public HTTPS URL for webhooks. For local tests, use a tunnel like Cloudflare Tunnel or ngrok, then set:
- `BASE_URL=https://your-tunnel-url`

Restart the app to set the webhook.

## 2) Deploy to Render (recommended)

1. Create a **Postgres** database in Render.
2. Create a **Web Service** from this GitHub repo (Docker).
3. Set env vars in Render:
- `BOT_TOKEN`
- `DATABASE_URL` (Render provides)
- `BASE_URL` = your Render service URL (e.g. `https://yourapp.onrender.com`)
- `WEBHOOK_SECRET` = a long random string
- `O365_TENANT_ID`, `O365_CLIENT_ID`, `O365_CLIENT_SECRET`, `O365_MAILBOX`
- Optional: `MANAGER_TELEGRAM_IDS` (comma-separated)

4. Run migrations on Render:
- Open Render Shell and run:

```bash
alembic upgrade head
```

Then deploy normally.

## 3) Telegram commands

User:
- `/start`
- `/register`
- `/login`
- `/book`
- `/cancel`
- `/reschedule`
- `/clockin`
- `/clockout`

Manager:
- `/rooms [page] [search]`
- `/report today|7d|YYYY-MM-DD YYYY-MM-DD [csv]`

Examples:
- `/rooms 0`
- `/rooms 0 roxanne`
- `/report today csv`
- `/report 7d csv`

## 4) Notes
- Booking rule: strictly **one booking** in the next 24 hours per user.
- O365 sync is best-effort; failures set `o365_sync_status=failed`. Background job retries can be extended.
- For production multi-instance, replace MemoryStorage with Redis storage.
