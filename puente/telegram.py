"""Telegram: ask you for permission with buttons, and send you notices.

Only messages from YOUR chat (telegram.chat_id) are ever accepted.
A single thread reads Telegram; questions wait on it.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
import uuid
from dataclasses import dataclass

from .messages import t, yes_or_no


@dataclass
class Answer:
    approved: bool | None   # True yes, False no, None no answer
    text: str | None = None  # what you wrote, if you answered with text
    stop: bool = False       # you pressed STOP ALL


class _Question:
    def __init__(self):
        self.id = uuid.uuid4().hex[:10]
        self.message_id = None
        self.event = threading.Event()
        self.answer = Answer(None)


class Telegram:
    def __init__(self, token: str, chat_id: str, lang: str = "en"):
        self.token = token
        self.chat_id = str(chat_id)
        self.lang = lang
        self._pending: list[_Question] = []
        self._lock = threading.Lock()
        self._thread = None

    # --- low level -----------------------------------------------------------
    def call(self, method: str, data: dict, timeout: int = 30) -> dict:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        body = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def send(self, text: str, buttons: list[list[dict]] | None = None) -> int | None:
        data = {"chat_id": self.chat_id, "text": text[:4000]}
        if buttons:
            data["reply_markup"] = {"inline_keyboard": buttons}
        try:
            return (self.call("sendMessage", data).get("result") or {}).get("message_id")
        except Exception as exc:  # never break the work because a notice failed
            print(f"[telegram] could not send: {exc}", flush=True)
            return None

    def _close(self, q: _Question, label: str) -> None:
        if q.message_id:
            try:
                self.call("editMessageReplyMarkup", {"chat_id": self.chat_id, "message_id": q.message_id,
                                                     "reply_markup": {"inline_keyboard": []}})
                self.call("sendMessage", {"chat_id": self.chat_id, "text": label,
                                          "reply_to_message_id": q.message_id})
            except Exception:
                pass

    # --- reading -------------------------------------------------------------
    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._listen, daemon=True, name="telegram")
            self._thread.start()

    def _listen(self) -> None:
        offset = 0
        try:  # skip anything that arrived while Puente was off
            last = self.call("getUpdates", {"offset": -1, "limit": 1}).get("result", [])
            offset = last[-1]["update_id"] + 1 if last else 0
        except Exception:
            pass
        while True:
            try:
                updates = self.call("getUpdates", {"offset": offset, "timeout": 25}, timeout=35).get("result", [])
            except Exception:
                time.sleep(5)
                continue
            for upd in updates:
                offset = max(offset, upd["update_id"] + 1)
                try:
                    self._handle(upd)
                except Exception as exc:
                    print(f"[telegram] update not processed: {exc}", flush=True)

    def _handle(self, upd: dict) -> None:
        cb = upd.get("callback_query")
        if cb:
            chat = str(((cb.get("message") or {}).get("chat") or {}).get("id", ""))
            sender = str((cb.get("from") or {}).get("id", ""))
            if chat != self.chat_id or sender != self.chat_id:
                return  # only YOUR private chat: in a group, anyone could press YES
            try:
                self.call("answerCallbackQuery", {"callback_query_id": cb["id"]})
            except Exception:
                pass
            kind, _, qid = str(cb.get("data", "")).partition(":")
            with self._lock:
                q = next((x for x in self._pending if x.id == qid and not x.event.is_set()), None)
            if q:
                if kind == "yes":
                    self._resolve(q, Answer(True), t("answered_yes", self.lang))
                elif kind == "no":
                    self._resolve(q, Answer(False), t("answered_no", self.lang))
                elif kind == "stop":
                    self._resolve(q, Answer(False, stop=True), t("answered_stop", self.lang))
            return
        msg = upd.get("message") or {}
        if str((msg.get("chat") or {}).get("id", "")) != self.chat_id or not msg.get("text"):
            return
        if str((msg.get("from") or {}).get("id", "")) != self.chat_id:
            return
        replied = (msg.get("reply_to_message") or {}).get("message_id")
        with self._lock:
            open_qs = [x for x in self._pending if not x.event.is_set()]
            if replied:
                open_qs = [x for x in open_qs if x.message_id == replied]
        if len(open_qs) != 1:
            if len(open_qs) > 1:  # several questions waiting: a loose "yes" could approve the wrong one
                self.send(t("several", self.lang))
            return
        q = open_qs[0]
        word = yes_or_no(msg["text"])
        if word == "yes":
            self._resolve(q, Answer(True), t("answered_yes", self.lang))
        elif word == "no":
            self._resolve(q, Answer(False), t("answered_no", self.lang))
        else:
            self._resolve(q, Answer(False, text=msg["text"]), t("answered_text", self.lang))

    def _resolve(self, q: _Question, answer: Answer, label: str) -> None:
        with self._lock:
            if q.event.is_set():
                return
            q.answer = answer
            q.event.set()
        self._close(q, label)

    # --- asking --------------------------------------------------------------
    def ask(self, text: str, timeout: int, with_stop: bool = True) -> Answer:
        """Send a question with YES / NO (/ STOP ALL) and wait. Blocking: call it from a thread."""
        self.start()
        q = _Question()
        row = [{"text": t("yes", self.lang), "callback_data": f"yes:{q.id}"},
               {"text": t("no", self.lang), "callback_data": f"no:{q.id}"}]
        buttons = [row] + ([[{"text": t("stop", self.lang), "callback_data": f"stop:{q.id}"}]] if with_stop else [])
        with self._lock:
            self._pending.append(q)
        try:
            q.message_id = self.send(text, buttons)
            if q.message_id is None:
                return Answer(None)
            if not q.event.wait(timeout):
                self._resolve(q, Answer(None), t("timeout", self.lang))
            return q.answer
        finally:
            with self._lock:
                if q in self._pending:
                    self._pending.remove(q)
