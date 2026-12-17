"""Minimal zero-dependency Telegram Bot API client using stdlib urllib."""

import json
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request


class TelegramAPIError(RuntimeError):
    """Raised when Telegram Bot API returns an error response."""


class TelegramClient:
    """HTTP client for Telegram Bot API methods."""

    def __init__(self, token: str):
        self.base_url = f"https://api.telegram.org/bot{token}"

    def call(
        self, method: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 35
    ) -> Any:
        url = f"{self.base_url}/{method}"
        body = json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise TelegramAPIError(f"HTTP {exc.code} on {method}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise TelegramAPIError(f"Network error on {method}: {exc.reason}") from exc

        if not parsed.get("ok"):
            raise TelegramAPIError(f"API error on {method}: {parsed}")
        return parsed.get("result")

    def get_updates(self, offset: Optional[int], timeout: int = 30) -> List[Dict[str, Any]]:
        params: Dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            params["offset"] = offset
        return self.call("getUpdates", params, timeout=timeout + 5) or []

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: str = "HTML",
    ) -> Any:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self.call("sendMessage", payload, timeout=15)

    def send_photo(
        self,
        chat_id: int,
        photo_file_id: str,
        caption: str = "",
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: str = "HTML",
    ) -> Any:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "photo": photo_file_id,
            "caption": caption,
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self.call("sendPhoto", payload, timeout=15)

    def send_document(
        self,
        chat_id: int,
        document_file_id: str,
        caption: str = "",
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: str = "HTML",
    ) -> Any:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "document": document_file_id,
            "caption": caption,
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self.call("sendDocument", payload, timeout=15)

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        reply_markup: Optional[Dict[str, Any]] = None,
        parse_mode: str = "HTML",
    ) -> Any:
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": parse_mode,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return self.call("editMessageText", payload, timeout=15)

    def answer_callback_query(self, callback_query_id: str, text: str = "") -> Any:
        payload: Dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        return self.call("answerCallbackQuery", payload, timeout=10)
