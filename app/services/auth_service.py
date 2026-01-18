from __future__ import annotations

import re
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match(email.strip()))


async def get_user_by_telegram_id(db: AsyncSession, telegram_user_id: int) -> User | None:
    q = select(User).where(User.telegram_user_id == telegram_user_id).limit(1)
    return (await db.execute(q)).scalar_one_or_none()


async def create_user(db: AsyncSession, telegram_user_id: int, full_name: str, phone: str, email: str) -> User:
    user = User(
        telegram_user_id=telegram_user_id,
        full_name=full_name.strip(),
        phone=phone.strip(),
        email=email.strip(),
        role="user",
    )
    db.add(user)
    await db.flush()  # assigns user.id
    return user
