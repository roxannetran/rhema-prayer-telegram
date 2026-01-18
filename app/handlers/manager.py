from __future__ import annotations

from datetime import datetime, timedelta, timezone

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import manager_ids
from app.models import User
from app.services.report_service import fetch_report, report_to_csv_bytes

router = Router()


def _is_manager(message: Message) -> bool:
    return message.from_user.id in manager_ids()


@router.message(Command("rooms"))
async def rooms_cmd(message: Message, db: AsyncSession):
    if not _is_manager(message):
        await message.answer("Access denied")
        return

    # Usage: /rooms [page] [search]
    parts = (message.text or "").split()
    page = 0
    search = None
    if len(parts) >= 2:
        try:
            page = int(parts[1])
        except ValueError:
            search = parts[1]
    if len(parts) >= 3:
        search = parts[2]

    limit = 30
    offset = page * limit

    q = select(User).order_by(User.id.asc()).limit(limit).offset(offset)
    if search:
        # search by email/name or room_name pattern (prayer_room_{id})
        s = search.strip().lower()
        # naive filtering by name/email; room_name search supported via id extraction
        q = select(User).where(
            (User.email.ilike(f"%{s}%")) | (User.full_name.ilike(f"%{s}%"))
        ).order_by(User.id.asc()).limit(limit)

    users = (await db.execute(q)).scalars().all()
    if not users:
        await message.answer("No rooms/users found.")
        return

    lines = [f"Rooms (page {page})" + (f" search={search}" if search else "")]
    for u in users:
        lines.append(f"- <code>prayer_room_{u.id}</code> | {u.full_name} | {u.email}")

    lines.append("\nTip: /rooms 0  (page)  or /rooms 0 keyword")
    await message.answer("\n".join(lines))


@router.message(Command("report"))
async def report_cmd(message: Message, db: AsyncSession):
    if not _is_manager(message):
        await message.answer("Access denied")
        return

    # Usage:
    # /report today
    # /report 7d
    # /report 2026-01-01 2026-01-08
    # add 'csv' at end to export
    parts = (message.text or "").split()
    want_csv = "csv" in [p.lower() for p in parts]

    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)

    if len(parts) >= 2:
        arg1 = parts[1].lower()
        if arg1 == "today":
            pass
        elif arg1.endswith("d") and arg1[:-1].isdigit():
            days = int(arg1[:-1])
            start = now - timedelta(days=days)
            end = now
        else:
            # date range
            try:
                start = datetime.fromisoformat(parts[1]).replace(tzinfo=timezone.utc)
                if len(parts) >= 3 and parts[2].lower() != "csv":
                    end = datetime.fromisoformat(parts[2]).replace(tzinfo=timezone.utc)
                else:
                    end = start + timedelta(days=1)
            except Exception:
                await message.answer("Invalid args. Examples: /report today | /report 7d | /report 2026-01-01 2026-01-08")
                return

    rows = await fetch_report(db, start, end)
    total_minutes = sum(r.duration_minutes or 0 for r in rows)
    lines = [
        f"Report: <code>{start.isoformat()}</code> → <code>{end.isoformat()}</code>",
        f"Rows: <b>{len(rows)}</b>, Total minutes: <b>{total_minutes}</b>",
        "",
    ]

    for r in rows[:15]:
        lines.append(
            f"- {r.full_name} | <code>{r.room_name}</code> | "
            f"in={r.clock_in.isoformat() if r.clock_in else '-'} "
            f"out={r.clock_out.isoformat() if r.clock_out else '-'} "
            f"dur={r.duration_minutes if r.duration_minutes is not None else '-'}"
        )

    if len(rows) > 15:
        lines.append(f"... and {len(rows) - 15} more")

    await message.answer("\n".join(lines))

    if want_csv:
        data = report_to_csv_bytes(rows)
        f = BufferedInputFile(data, filename=f"report_{start.date()}_{end.date()}.csv")
        await message.answer_document(f)
