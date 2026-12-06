"""Pontos de entrada do tech-report.

Comandos:
  hello             envia a mensagem de teste diária (passo 1 do plano)
  alert             avisa no Telegram que o workflow falhou
  discover-chat-id  descobre o chat_id e o envia ao próprio bot
"""

import os
import sys

from . import telegram


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Variável de ambiente ausente: {name}")
    return value


def hello() -> int:
    telegram.send_message(
        _env("TELEGRAM_BOT_TOKEN"),
        _env("TELEGRAM_CHAT_ID"),
        "Tech Report: o esqueleto está no ar. Esta é a mensagem de teste das 7h.",
    )
    return 0


def alert() -> int:
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    telegram.send_message(
        _env("TELEGRAM_BOT_TOKEN"),
        _env("TELEGRAM_CHAT_ID"),
        f"Tech Report: a rotina de hoje falhou.\n{server}/{repo}/actions/runs/{run_id}",
    )
    return 0


def discover_chat_id() -> int:
    token = _env("TELEGRAM_BOT_TOKEN")
    chat_id = telegram.latest_chat_id(telegram.call(token, "getUpdates"))
    if chat_id is None:
        print("Nenhuma mensagem encontrada. Envie uma mensagem ao bot e rode de novo.")
        return 1
    # O repositório é público: esconde o valor dos logs e entrega só no Telegram.
    print(f"::add-mask::{chat_id}")
    telegram.send_message(
        token,
        chat_id,
        f"Seu chat_id é {chat_id}. Cadastre-o como secret TELEGRAM_CHAT_ID no repositório.",
    )
    print("chat_id enviado ao bot, confira no Telegram.")
    return 0


COMMANDS = {"hello": hello, "alert": alert, "discover-chat-id": discover_chat_id}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    command = args[0] if args else "hello"
    if command not in COMMANDS:
        print(f"Comando desconhecido: {command}. Use um de: {', '.join(COMMANDS)}")
        return 2
    try:
        return COMMANDS[command]()
    except telegram.TelegramError as error:
        print(f"Erro: {error}")
        return 1
