from __future__ import annotations

from datetime import datetime

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


SLOTS_PAGE_SIZE = 12


def format_slot(dt_utc: datetime) -> str:
    # show in UTC; user can adapt. For production, convert to TZ.
    return dt_utc.strftime("%Y-%m-%d %H:%M UTC")


def slots_keyboard(slots: list[datetime], page: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    start = page * SLOTS_PAGE_SIZE
    end = start + SLOTS_PAGE_SIZE
    page_slots = slots[start:end]

    for dt in page_slots:
        ts = int(dt.timestamp())
        builder.button(text=format_slot(dt), callback_data=f"slot:{ts}")

    # navigation
    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(InlineKeyboardButton(text="⬅️ Prev", callback_data=f"slots_page:{page-1}"))
    if end < len(slots):
        nav_row.append(InlineKeyboardButton(text="Next ➡️", callback_data=f"slots_page:{page+1}"))
    if nav_row:
        builder.row(*nav_row)

    builder.row(InlineKeyboardButton(text="Cancel", callback_data="slots_cancel"))
    return builder.as_markup()


def booking_confirm_keyboard(ts: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Confirm", callback_data=f"book_confirm:{ts}")
    builder.button(text="❌ Back", callback_data="book_back")
    return builder.as_markup()


def booking_manage_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Reschedule", callback_data=f"resched:{booking_id}")
    builder.button(text="🛑 Cancel", callback_data=f"cancel:{booking_id}")
    return builder.as_markup()
