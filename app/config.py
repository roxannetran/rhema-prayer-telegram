from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Telegram
    BOT_TOKEN: str

    # Database
    DATABASE_URL: str

    # Time
    TZ: str = "America/Toronto"
    BOOKING_STEP_MINUTES: int = 15
    CLOCKIN_EARLY_MINUTES: int = 10
    CLOCKOUT_LATE_MINUTES: int = 10

    # Managers (CSV telegram user ids)
    MANAGER_TELEGRAM_IDS: str = ""

    # Webhook
    BASE_URL: str
    WEBHOOK_SECRET: str

    # Office 365 (Microsoft Graph) - shared mailbox calendar
    O365_TENANT_ID: str | None = None
    O365_CLIENT_ID: str | None = None
    O365_CLIENT_SECRET: str | None = None
    O365_MAILBOX: str | None = None

    class Config:
        env_file = ".env"


settings = Settings()


def manager_ids() -> set[int]:
    s = settings.MANAGER_TELEGRAM_IDS.strip()
    if not s:
        return set()
    return {int(x.strip()) for x in s.split(",") if x.strip()}
