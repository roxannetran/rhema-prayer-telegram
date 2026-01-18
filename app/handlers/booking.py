from __future__ import annotations

from datetime import datetime, timezone

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.keyboards import (booking_confirm_keyboard, booking_manage_keyboard,
                           slots_keyboard)
from app.services.auth_service import get_user_by_telegram_id
from app.services.booking_service import (cancel_booking, create_booking,
                                          get_active_booking_in_next_24h,
                                          reschedule_booking)
from app.services.o365_service import create_event, delete_event, update_event
from app.utils_time import generate_slots_next_24h

router = Router()


class BookFSM(StatesGroup):
    selecting = State()
    rescheduling = State()


async def _ensure_user(message: Message, db: AsyncSession):
    user = await get_user_by_telegram_id(db, message.from_user.id)
    if not user:
        await message.answer("You haven't registered yet. Please use /register command.")
        return None
    return user


@router.message(Command("book"))
async def book_cmd(message: Message, db: AsyncSession, state: FSMContext):
    user = await _ensure_user(message, db)
    if not user:
        return

    existing = await get_active_booking_in_next_24h(db, user.id)
    if existing:
        await state.clear()
        await message.answer(
            f"You already have a booking within 24 hours ✅\n"
            f"Room: <code>{existing.room_name}</code>\n"
            f"Start: <code>{existing.start_at.isoformat()}</code>\n\n"
            "You can re-schedule or cancel the current booking:",
            reply_markup=booking_manage_keyboard(existing.id),
        )
        return

    await state.set_state(BookFSM.selecting)
    await state.update_data(page=0)
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await message.answer(
        "Select 1 slot in the next 24h (fixed booking is 1 hour):",
        reply_markup=slots_keyboard(slots, page=0),
    )


@router.callback_query(F.data.startswith("slots_page:"), BookFSM.selecting)
async def slots_page(cb: CallbackQuery, state: FSMContext):
    page = int(cb.data.split(":")[1])
    await state.update_data(page=page)
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await cb.message.edit_reply_markup(reply_markup=slots_keyboard(slots, page))
    await cb.answer()


@router.callback_query(F.data == "slots_cancel", BookFSM.selecting)
async def slots_cancel(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Booking is canceled.")
    await cb.answer()


@router.callback_query(F.data.startswith("slot:"), BookFSM.selecting)
async def slot_pick(cb: CallbackQuery, state: FSMContext):
    ts = int(cb.data.split(":")[1])
    await state.update_data(selected_ts=ts)
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    await cb.message.edit_text(
        f"Please select: <code>{dt.isoformat()}</code>\nConfirm booking?",
        reply_markup=booking_confirm_keyboard(ts),
    )
    await cb.answer()


@router.callback_query(F.data == "book_back", BookFSM.selecting)
async def book_back(cb: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    page = int(data.get("page", 0))
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await cb.message.edit_text(
        "Select 1 slot within next 24h (fixed booking is 1 hour):",
        reply_markup=slots_keyboard(slots, page=page),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("book_confirm:"), BookFSM.selecting)
async def book_confirm(cb: CallbackQuery, db: AsyncSession, state: FSMContext):
    user = await get_user_by_telegram_id(db, cb.from_user.id)
    if not user:
        await cb.answer("You haven't registered", show_alert=True)
        return

    ts = int(cb.data.split(":")[1])
    start_at = datetime.fromtimestamp(ts, tz=timezone.utc)

    try:
        async with db.begin():
            booking = await create_booking(db, user, start_at)

        # Sync O365 after commit
        subject = f"Prayer - {booking.room_name}"
        body = f"Booked by: {user.full_name}\nEmail: {user.email}\nPhone: {user.phone}\nBooking ID: {booking.id}"
        try:
            event_id = await create_event(
                subject=subject,
                body=body,
                location=booking.room_name,
                start_utc=booking.start_at,
                end_utc=booking.end_at,
            )
            booking.o365_event_id = event_id
            booking.o365_sync_status = "ok"
            booking.o365_sync_error = None
        except Exception as e:
            booking.o365_sync_status = "failed"
            booking.o365_sync_error = str(e)

        await db.commit()

        await state.clear()
        await cb.message.edit_text(
            f"Booking successfully ✅\n"
            f"Room: <code>{booking.room_name}</code>\n"
            f"Start: <code>{booking.start_at.isoformat()}</code>\n"
            f"End: <code>{booking.end_at.isoformat()}</code>\n"
            f"O365 sync: <code>{booking.o365_sync_status}</code>\n\n"
            "Use /clockin to start và /clockout to end the session.",
            reply_markup=booking_manage_keyboard(booking.id),
        )
        await cb.answer()
    except Exception as e:
        await cb.answer(str(e), show_alert=True)


@router.callback_query(F.data.startswith("cancel:"))
async def cancel_cb(cb: CallbackQuery, db: AsyncSession):
    booking_id = int(cb.data.split(":")[1])
    user = await get_user_by_telegram_id(db, cb.from_user.id)
    if not user:
        await cb.answer("You haven't registered", show_alert=True)
        return

    # Only allow cancelling user's own booking
    from sqlalchemy import select

    from app.models import Booking

    booking = (await db.execute(select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id))).scalar_one_or_none()
    if not booking:
        await cb.answer("Booking not found", show_alert=True)
        return

    try:
        async with db.begin():
            await cancel_booking(db, booking)

        # O365 delete best-effort
        if booking.o365_event_id:
            try:
                await delete_event(event_id=booking.o365_event_id)
                booking.o365_sync_status = "ok"
                booking.o365_sync_error = None
            except Exception as e:
                booking.o365_sync_status = "failed"
                booking.o365_sync_error = str(e)
            await db.commit()

        await cb.message.edit_text("Booking is canceled ✅")
        await cb.answer()
    except Exception as e:
        await cb.answer(str(e), show_alert=True)


@router.callback_query(F.data.startswith("resched:"))
async def resched_start(cb: CallbackQuery, state: FSMContext):
    booking_id = int(cb.data.split(":")[1])
    await state.set_state(BookFSM.rescheduling)
    await state.update_data(booking_id=booking_id, page=0)
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await cb.message.edit_text(
        "Select new slot within next 24h:",
        reply_markup=slots_keyboard(slots, page=0),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("slots_page:"), BookFSM.rescheduling)
async def resched_slots_page(cb: CallbackQuery, state: FSMContext):
    page = int(cb.data.split(":")[1])
    await state.update_data(page=page)
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await cb.message.edit_reply_markup(reply_markup=slots_keyboard(slots, page))
    await cb.answer()


@router.callback_query(F.data.startswith("slot:"), BookFSM.rescheduling)
async def resched_pick(cb: CallbackQuery, state: FSMContext):
    ts = int(cb.data.split(":")[1])
    data = await state.get_data()
    booking_id = int(data["booking_id"])
    await state.update_data(selected_ts=ts)
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    await cb.message.edit_text(
        f"Re-schedule booking <code>#{booking_id}</code> to: <code>{dt.isoformat()}</code>\nConfirm?",
        reply_markup=booking_confirm_keyboard(ts),
    )
    await cb.answer()


@router.callback_query(F.data.startswith("book_confirm:"), BookFSM.rescheduling)
async def resched_confirm(cb: CallbackQuery, db: AsyncSession, state: FSMContext):
    user = await get_user_by_telegram_id(db, cb.from_user.id)
    if not user:
        await cb.answer("You haven't registered", show_alert=True)
        return

    data = await state.get_data()
    booking_id = int(data["booking_id"])
    ts = int(cb.data.split(":")[1])
    new_start = datetime.fromtimestamp(ts, tz=timezone.utc)

    from sqlalchemy import select

    from app.models import Booking

    booking = (await db.execute(select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id))).scalar_one_or_none()
    if not booking:
        await cb.answer("Booking not found", show_alert=True)
        return

    try:
        async with db.begin():
            await reschedule_booking(db, booking, new_start)

        # O365 update best-effort
        subject = f"Prayer - {booking.room_name}"
        body = f"Booked by: {user.full_name}\nEmail: {user.email}\nPhone: {user.phone}\nBooking ID: {booking.id}"
        try:
            if booking.o365_event_id:
                await update_event(
                    event_id=booking.o365_event_id,
                    subject=subject,
                    body=body,
                    location=booking.room_name,
                    start_utc=booking.start_at,
                    end_utc=booking.end_at,
                )
            else:
                event_id = await create_event(
                    subject=subject,
                    body=body,
                    location=booking.room_name,
                    start_utc=booking.start_at,
                    end_utc=booking.end_at,
                )
                booking.o365_event_id = event_id
            booking.o365_sync_status = "ok"
            booking.o365_sync_error = None
        except Exception as e:
            booking.o365_sync_status = "failed"
            booking.o365_sync_error = str(e)

        await db.commit()
        await state.clear()

        await cb.message.edit_text(
            f"Re-scheduled successfully ✅\n"
            f"Start: <code>{booking.start_at.isoformat()}</code>\n"
            f"End: <code>{booking.end_at.isoformat()}</code>\n"
            f"O365 sync: <code>{booking.o365_sync_status}</code>",
            reply_markup=booking_manage_keyboard(booking.id),
        )
        await cb.answer()
    except Exception as e:
        await cb.answer(str(e), show_alert=True)


@router.message(Command("cancel"))
async def cancel_cmd(message: Message, db: AsyncSession):
    user = await _ensure_user(message, db)
    if not user:
        return
    booking = await get_active_booking_in_next_24h(db, user.id)
    if not booking:
        await message.answer("You don't have any booking in next 24h.")
        return
    await message.answer("Hủy booking này?", reply_markup=booking_manage_keyboard(booking.id))


@router.message(Command("reschedule"))
async def reschedule_cmd(message: Message, db: AsyncSession, state: FSMContext):
    user = await _ensure_user(message, db)
    if not user:
        return
    booking = await get_active_booking_in_next_24h(db, user.id)
    if not booking:
        await message.answer("You don't have any booking in next 24h.")
        return
    await state.set_state(BookFSM.rescheduling)
    await state.update_data(booking_id=booking.id, page=0)
    slots = generate_slots_next_24h(settings.BOOKING_STEP_MINUTES)
    await message.answer("Select a new slot in next 24h:", reply_markup=slots_keyboard(slots, 0))
