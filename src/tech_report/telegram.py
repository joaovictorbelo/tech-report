"""Cliente mínimo da Bot API do Telegram, só com a biblioteca padrão."""

import json
import urllib.error
import urllib.request

API_URL = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(RuntimeError):
    pass


def call(token: str, method: str, payload: dict | None = None) -> object:
    """Chama um método da Bot API e devolve o campo `result`.

    As mensagens de erro citam só o método, nunca a URL, para o token
    não vazar em logs públicos do GitHub Actions.
    """
    request = urllib.request.Request(
        API_URL.format(token=token, method=method),
        data=json.dumps(payload or {}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        raise TelegramError(f"{method} falhou: HTTP {error.code}") from None
    except urllib.error.URLError:
        raise TelegramError(f"{method} falhou: sem conexão com o Telegram") from None
    if not body.get("ok"):
        raise TelegramError(f"{method} falhou: {body.get('description', 'erro desconhecido')}")
    return body["result"]


def send_message(token: str, chat_id: int | str, text: str) -> None:
    call(token, "sendMessage", {"chat_id": chat_id, "text": text, "disable_web_page_preview": True})


def latest_chat_id(updates: list[dict]) -> int | None:
    """Devolve o chat_id da mensagem mais recente recebida pelo bot."""
    for update in reversed(updates):
        message = update.get("message") or update.get("edited_message")
        if message and "chat" in message:
            return message["chat"]["id"]
    return None
