from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, PrayerSession, User


@dataclass
class BookingResult:
    booking: Booking
    created: bool


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(timezone.utc)


async def get_active_booking_in_next_24h(db: AsyncSession, user_id: int) -> Booking | None:
    now = datetime.now(timezone.utc)
    q = select(Booking).where(
        Booking.user_id == user_id,
        Booking.status == "booked",
        Booking.start_at >= now,
        Booking.start_at < now + timedelta(hours=24),
    ).order_by(Booking.start_at.asc()).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


async def get_upcoming_booking(db: AsyncSession, user_id: int) -> Booking | None:
    now = datetime.now(timezone.utc)
    q = select(Booking).where(
        Booking.user_id == user_id,
        Booking.status == "booked",
        Booking.end_at > now,
    ).order_by(Booking.start_at.asc()).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


async def create_booking(db: AsyncSession, user: User, start_at_utc: datetime) -> Booking:
    start_at_utc = ensure_utc(start_at_utc)
    now = datetime.now(timezone.utc)

    if start_at_utc < now or start_at_utc > now + timedelta(hours=24):
        raise ValueError("Start time must be within next 24 hours")

    # Transaction boundary: caller should wrap in session.begin()
    existing = await get_active_booking_in_next_24h(db, user.id)
    if existing:
        raise ValueError("You already have a booking in the next 24 hours")

    booking = Booking(
        user_id=user.id,
        room_name=f"prayer_room_{user.id}",
        start_at=start_at_utc,
        end_at=start_at_utc + timedelta(hours=1),
        status="booked",
        o365_sync_status="pending",
    )
    db.add(booking)
    await db.flush()  # booking.id
    return booking


async def cancel_booking(db: AsyncSession, booking: Booking) -> None:
    if booking.status != "booked":
        raise ValueError("Only booked bookings can be cancelled")
    booking.status = "cancelled"
    booking.o365_sync_status = "pending"
    await db.flush()


async def reschedule_booking(db: AsyncSession, booking: Booking, new_start_at_utc: datetime) -> None:
    if booking.status != "booked":
        raise ValueError("Only booked bookings can be rescheduled")

    new_start_at_utc = ensure_utc(new_start_at_utc)
    now = datetime.now(timezone.utc)
    if new_start_at_utc < now or new_start_at_utc > now + timedelta(hours=24):
        raise ValueError("New start time must be within next 24 hours")

    # Rule: still 1 booking/24h; but this booking already counts, so no need to block.
    booking.start_at = new_start_at_utc
    booking.end_at = new_start_at_utc + timedelta(hours=1)
    booking.o365_sync_status = "pending"
    await db.flush()


async def clock_in(db: AsyncSession, booking: Booking, early_minutes: int) -> PrayerSession:
    now = datetime.now(timezone.utc)
    if now < booking.start_at - timedelta(minutes=early_minutes) or now > booking.end_at:
        raise ValueError("Clock-in not allowed at this time")

    q = select(PrayerSession).where(PrayerSession.booking_id == booking.id)
    sess = (await db.execute(q)).scalar_one_or_none()
    if not sess:
        sess = PrayerSession(booking_id=booking.id)
        db.add(sess)
        await db.flush()

    if sess.clock_in_at is not None:
        raise ValueError("Already clocked in")

    sess.clock_in_at = now
    await db.flush()
    return sess


async def clock_out(db: AsyncSession, booking: Booking, late_minutes: int) -> PrayerSession:
    now = datetime.now(timezone.utc)
    q = select(PrayerSession).where(PrayerSession.booking_id == booking.id)
    sess = (await db.execute(q)).scalar_one_or_none()

    if not sess or not sess.clock_in_at:
        raise ValueError("You haven't clocked in yet")
    if sess.clock_out_at is not None:
        raise ValueError("Already clocked out")

    # optional clamp
    max_out = booking.end_at + timedelta(minutes=late_minutes)
    if now > max_out:
        now = max_out

    sess.clock_out_at = now
    delta = sess.clock_out_at - sess.clock_in_at
    sess.duration_minutes = max(0, int(delta.total_seconds() // 60))
    booking.status = "completed"
    await db.flush()
    return sess
