"""Reminders sent to your Telegram at a given time."""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import Config
from .messages import t
from .store import read_json, write_json
from .telegram import Telegram


class Reminders:
    def __init__(self, cfg: Config, telegram: Telegram | None, timezone: str = "UTC"):
        self.cfg = cfg
        self.telegram = telegram
        self.tz = ZoneInfo(timezone)
        self.file = cfg.data_path / "reminders.json"

    def create(self, text: str, when: str) -> str:
        if not self.telegram:
            return "Reminders need Telegram configured."
        try:
            moment = datetime.strptime(when.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=self.tz)
        except ValueError:
            return "Use the format YYYY-MM-DD HH:MM for 'when'."
        if moment <= datetime.now(self.tz):
            return "That time has already passed."
        items = read_json(self.file, [])
        item = {"id": uuid.uuid4().hex[:6], "text": text[:1000], "when": moment.isoformat()}
        items.append(item)
        write_json(self.file, items)
        return f"Reminder {item['id']} saved for {when} ({self.tz.key})."

    def list(self) -> str:
        items = read_json(self.file, [])
        return "\n".join(f"- {i['id']} · {i['when']} · {i['text']}" for i in items) or "No reminders."

    def delete(self, reminder_id: str) -> str:
        items = read_json(self.file, [])
        kept = [i for i in items if i["id"] != reminder_id.strip()]
        if len(kept) == len(items):
            return "That reminder does not exist."
        write_json(self.file, kept)
        return "Reminder deleted."

    async def loop(self) -> None:
        while True:
            try:
                now = datetime.now(self.tz)
                items = read_json(self.file, [])
                due = [i for i in items if datetime.fromisoformat(i["when"]) <= now]
                if due and self.telegram:
                    for i in due:
                        self.telegram.send(f"⏰ {t('reminder', self.cfg.language)}\n\n{i['text']}")
                    write_json(self.file, [i for i in items if i not in due])
            except Exception as exc:
                print(f"[reminders] {exc}", flush=True)
            await asyncio.sleep(30)
