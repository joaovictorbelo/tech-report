"""Cliente mínimo da Bot API do Telegram, só com a biblioteca padrão."""

import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

RETRIES = 2
RETRY_DELAY = 3.0
API_URL = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(RuntimeError):
    pass


def _post(token: str, method: str, data: bytes, content_type: str) -> object:
    """Envia a requisição e devolve o campo `result`.

    As mensagens de erro citam só o método, nunca a URL, para o token
    não vazar em logs públicos do GitHub Actions.
    """
    request = urllib.request.Request(
        API_URL.format(token=token, method=method), data=data, headers={"Content-Type": content_type}
    )
    body = None
    for attempt in range(RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.load(response)
            break
        except urllib.error.HTTPError as error:
            raise TelegramError(f"{method} falhou: HTTP {error.code}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if attempt < RETRIES:  # falha de rede costuma ser passageira: tenta de novo
                time.sleep(RETRY_DELAY)
                continue
            kind = type(getattr(error, "reason", error)).__name__
            raise TelegramError(f"{method} falhou: sem conexão com o Telegram ({kind})") from None
    if not body.get("ok"):
        raise TelegramError(f"{method} falhou: {body.get('description', 'erro desconhecido')}")
    return body["result"]


def call(token: str, method: str, payload: dict | None = None) -> object:
    return _post(token, method, json.dumps(payload or {}).encode(), "application/json")


def send_message(token: str, chat_id: int | str, text: str, parse_mode: str | None = None) -> None:
    payload = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if parse_mode:
        payload["parse_mode"] = parse_mode
    call(token, "sendMessage", payload)


def build_multipart(fields: dict[str, str], file_field: str, path: Path) -> tuple[bytes, str]:
    """Monta um corpo multipart/form-data com campos de texto e um arquivo."""
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    header = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    )
    parts.append(header.encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def send_photo(
    token: str, chat_id: int | str, path: str | Path, caption: str | None = None, parse_mode: str | None = None
) -> None:
    fields = {"chat_id": str(chat_id)}
    if caption:
        fields["caption"] = caption
    if parse_mode:
        fields["parse_mode"] = parse_mode
    body, content_type = build_multipart(fields, "photo", Path(path))
    _post(token, "sendPhoto", body, content_type)


def latest_chat_id(updates: list[dict]) -> int | None:
    """Devolve o chat_id da mensagem mais recente recebida pelo bot."""
    for update in reversed(updates):
        message = update.get("message") or update.get("edited_message")
        if message and "chat" in message:
            return message["chat"]["id"]
    return None
