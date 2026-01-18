from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.auth_service import get_user_by_telegram_id
from app.services.booking_service import (clock_in, clock_out,
                                          get_upcoming_booking)

router = Router()


@router.message(Command("clockin"))
async def clockin_cmd(message: Message, db: AsyncSession):
    user = await get_user_by_telegram_id(db, message.from_user.id)
    if not user:
        await message.answer("You haven't registered yet. Please use /register command.")
        return

    booking = await get_upcoming_booking(db, user.id)
    if not booking:
        await message.answer("There is no booking to clock-in.")
        return

    try:
        async with db.begin():
            sess = await clock_in(db, booking, early_minutes=settings.CLOCKIN_EARLY_MINUTES)
        await message.answer(
            f"Clock-in ✅\n"
            f"Booking: <code>#{booking.id}</code>\n"
            f"Time: <code>{sess.clock_in_at.isoformat()}</code>"
        )
    except Exception as e:
        await message.answer(f"Cannot clock-in: {e}")


@router.message(Command("clockout"))
async def clockout_cmd(message: Message, db: AsyncSession):
    user = await get_user_by_telegram_id(db, message.from_user.id)
    if not user:
        await message.answer("You haven't registered yet. Please use /register command.")
        return

    booking = await get_upcoming_booking(db, user.id)
    if not booking:
        await message.answer("There is no booking to clock-out.")
        return

    try:
        async with db.begin():
            sess = await clock_out(db, booking, late_minutes=settings.CLOCKOUT_LATE_MINUTES)
        await message.answer(
            f"Clock-out ✅\n"
            f"Booking: <code>#{booking.id}</code>\n"
            f"In: <code>{sess.clock_in_at.isoformat() if sess.clock_in_at else ''}</code>\n"
            f"Out: <code>{sess.clock_out_at.isoformat() if sess.clock_out_at else ''}</code>\n"
            f"Duration: <code>{sess.duration_minutes} minutes</code>"
        )
    except Exception as e:
        await message.answer(f"Cannot clock-out: {e}")
