from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, Booking, PrayerSession


@dataclass
class ReportRow:
    full_name: str
    phone: str
    email: str
    room_name: str
    booking_start: datetime
    booking_end: datetime
    clock_in: datetime | None
    clock_out: datetime | None
    duration_minutes: int | None


async def fetch_report(db: AsyncSession, start_utc: datetime, end_utc: datetime) -> list[ReportRow]:
    start_utc = start_utc.astimezone(timezone.utc)
    end_utc = end_utc.astimezone(timezone.utc)

    q = (
        select(
            User.full_name,
            User.phone,
            User.email,
            Booking.room_name,
            Booking.start_at,
            Booking.end_at,
            PrayerSession.clock_in_at,
            PrayerSession.clock_out_at,
            PrayerSession.duration_minutes,
        )
        .join(Booking, Booking.user_id == User.id)
        .outerjoin(PrayerSession, PrayerSession.booking_id == Booking.id)
        .where(Booking.start_at >= start_utc, Booking.start_at < end_utc)
        .order_by(Booking.start_at.asc())
    )

    rows = (await db.execute(q)).all()
    return [
        ReportRow(
            full_name=r[0],
            phone=r[1],
            email=r[2],
            room_name=r[3],
            booking_start=r[4],
            booking_end=r[5],
            clock_in=r[6],
            clock_out=r[7],
            duration_minutes=r[8],
        )
        for r in rows
    ]


def report_to_csv_bytes(rows: list[ReportRow]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "full_name",
        "phone",
        "email",
        "room_name",
        "booking_start_utc",
        "booking_end_utc",
        "clock_in_utc",
        "clock_out_utc",
        "duration_minutes",
    ])
    for r in rows:
        w.writerow([
            r.full_name,
            r.phone,
            r.email,
            r.room_name,
            r.booking_start.isoformat() if r.booking_start else "",
            r.booking_end.isoformat() if r.booking_end else "",
            r.clock_in.isoformat() if r.clock_in else "",
            r.clock_out.isoformat() if r.clock_out else "",
            r.duration_minutes if r.duration_minutes is not None else "",
        ])
    return buf.getvalue().encode("utf-8")
