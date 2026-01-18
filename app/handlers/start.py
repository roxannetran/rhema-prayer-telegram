from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.auth_service import get_user_by_telegram_id

router = Router()


@router.message(Command("start"))
async def start_cmd(message: Message, db: AsyncSession):
    tg_id = message.from_user.id
    user = await get_user_by_telegram_id(db, tg_id)
    if not user:
        await message.answer(
            "Hello! You haven't registered yet.\n\nPlease use /register command to register (name, phone, email)."
        )
        return
    await message.answer(
        f"Hi <b>{user.full_name}</b> ✅\n"
        f"Your room: <code>prayer_room_{user.id}</code>\n\n"
        "Please use /book for booking, /clockin and /clockout to start and end the session."
    )


@router.message(Command("login"))
async def login_cmd(message: Message, db: AsyncSession):
    tg_id = message.from_user.id
    user = await get_user_by_telegram_id(db, tg_id)
    if not user:
        await message.answer("You haven't registered yet. Please use /register command to register first")
        return
    await message.answer(f"You have logged in ✅ (room: <code>prayer_room_{user.id}</code>)")
