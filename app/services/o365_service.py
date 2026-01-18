from __future__ import annotations

from datetime import datetime

import httpx
import msal

from app.config import settings

GRAPH = "https://graph.microsoft.com/v1.0"


def _require_o365():
    if not all([settings.O365_TENANT_ID, settings.O365_CLIENT_ID, settings.O365_CLIENT_SECRET, settings.O365_MAILBOX]):
        raise RuntimeError("O365 is not configured")


def _get_token() -> str:
    _require_o365()
    app = msal.ConfidentialClientApplication(
        settings.O365_CLIENT_ID,
        authority=f"https://login.microsoftonline.com/{settings.O365_TENANT_ID}",
        client_credential=settings.O365_CLIENT_SECRET,
    )
    res = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    if "access_token" not in res:
        raise RuntimeError(f"MSAL token error: {res}")
    return res["access_token"]


async def create_event(*, subject: str, body: str, location: str, start_utc: datetime, end_utc: datetime) -> str:
    token = _get_token()
    payload = {
        "subject": subject,
        "body": {"contentType": "Text", "content": body},
        "location": {"displayName": location},
        "start": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"},
    }
    url = f"{GRAPH}/users/{settings.O365_MAILBOX}/calendar/events"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(url, json=payload, headers={"Authorization": f"Bearer {token}"})
        r.raise_for_status()
        return r.json()["id"]


async def update_event(*, event_id: str, subject: str, body: str, location: str, start_utc: datetime, end_utc: datetime) -> None:
    token = _get_token()
    payload = {
        "subject": subject,
        "body": {"contentType": "Text", "content": body},
        "location": {"displayName": location},
        "start": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"},
    }
    url = f"{GRAPH}/users/{settings.O365_MAILBOX}/calendar/events/{event_id}"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.patch(url, json=payload, headers={"Authorization": f"Bearer {token}"})
        r.raise_for_status()


async def delete_event(*, event_id: str) -> None:
    token = _get_token()
    url = f"{GRAPH}/users/{settings.O365_MAILBOX}/calendar/events/{event_id}"
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.delete(url, headers={"Authorization": f"Bearer {token}"})
        # 204 = deleted, 404 = already gone
        if r.status_code not in (204, 404):
            r.raise_for_status()
