from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.models import Booking, PrayerSession
from app.services import o365_service


async def auto_clockout_stale_sessions() -> int:
    """Auto clock-out sessions that were clocked in but never clocked out, after booking window."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)  # don't scan forever

    async with SessionLocal() as db:
        q = (
            select(PrayerSession, Booking)
            .join(Booking, Booking.id == PrayerSession.booking_id)
            .where(
                PrayerSession.clock_in_at.is_not(None),
                PrayerSession.clock_out_at.is_(None),
                Booking.end_at < now - timedelta(minutes=settings.CLOCKOUT_LATE_MINUTES),
                Booking.end_at > cutoff,
            )
        )
        pairs = (await db.execute(q)).all()
        n = 0
        for sess, booking in pairs:
            sess.clock_out_at = booking.end_at
            delta = sess.clock_out_at - sess.clock_in_at
            sess.duration_minutes = max(0, int(delta.total_seconds() // 60))
            booking.status = "completed"
            n += 1
        if n:
            await db.commit()
        return n


async def retry_o365_sync(limit: int = 20) -> int:
    """Retry calendar sync for bookings with pending status."""
    async with SessionLocal() as db:
        q = (
            select(Booking)
            .where(Booking.o365_sync_status == "pending", Booking.status.in_(["booked", "cancelled"]))
            .order_by(Booking.updated_at.asc())
            .limit(limit)
        )
        bookings = (await db.execute(q)).scalars().all()
        n = 0
        for b in bookings:
            try:
                subject = f"Prayer - {b.room_name}"
                body = f"Booking ID: {b.id}\nRoom: {b.room_name}"
                location = b.room_name

                if b.status == "booked":
                    if b.o365_event_id:
                        await o365_service.update_event(
                            event_id=b.o365_event_id,
                            subject=subject,
                            body=body,
                            location=location,
                            start_utc=b.start_at,
                            end_utc=b.end_at,
                        )
                    else:
                        event_id = await o365_service.create_event(
                            subject=subject,
                            body=body,
                            location=location,
                            start_utc=b.start_at,
                            end_utc=b.end_at,
                        )
                        b.o365_event_id = event_id

                elif b.status == "cancelled":
                    if b.o365_event_id:
                        await o365_service.delete_event(event_id=b.o365_event_id)

                b.o365_sync_status = "ok"
                b.o365_sync_error = None
                n += 1
            except Exception as e:
                b.o365_sync_status = "failed"
                b.o365_sync_error = str(e)

        if bookings:
            await db.commit()
        return n
