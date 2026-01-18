from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Update
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Request

from app.config import settings
from app.handlers import booking, clock, manager, register, start
from app.middleware import DBSessionMiddleware
from app.services.jobs import auto_clockout_stale_sessions, retry_o365_sync

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("RhemaPrayerBot")

bot = Bot(
    token=settings.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
dp.update.middleware(DBSessionMiddleware())

# Routers
for r in (start.router, register.router, booking.router, clock.router, manager.router):
    dp.include_router(r)

app = FastAPI()
scheduler = AsyncIOScheduler()


@app.on_event("startup")
async def on_startup():
    # Telegram webhook
    webhook_url = f"{settings.BASE_URL}/telegram/webhook/{settings.WEBHOOK_SECRET}"

    # local dev: skip set_webhook if BASE_URL is localhost
    if "localhost" in settings.BASE_URL or settings.BASE_URL.startswith("http://"):
        return

    await bot.set_webhook(webhook_url, drop_pending_updates=True)
    log.info("Webhook set: %s", webhook_url)

    # Background jobs
    scheduler.add_job(auto_clockout_stale_sessions, "interval", minutes=5, id="auto_clockout")
    scheduler.add_job(retry_o365_sync, "interval", minutes=3, id="retry_o365_sync")
    scheduler.start()


@app.on_event("shutdown")
async def on_shutdown():
    scheduler.shutdown(wait=False)
    await bot.delete_webhook(drop_pending_updates=False)
    await bot.session.close()


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.post("/telegram/webhook/{secret}")
async def telegram_webhook(secret: str, request: Request):
    if secret != settings.WEBHOOK_SECRET:
        raise HTTPException(status_code=404)

    data = await request.json()
    update = Update.model_validate(data)
    await dp.feed_update(bot, update)
    return {"ok": True}
