"""Envio de e-mail por SMTP, só com a biblioteca padrão."""

import mimetypes
import os
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Callable, Mapping


class MailError(RuntimeError):
    transient = False  # True quando vale tentar de novo (rede, resposta temporária do servidor)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    user: str
    password: str
    sender: str
    to: tuple[str, ...]


def settings_from_env(env: Mapping[str, str] | None = None) -> Settings:
    """Lê as configurações de SMTP do ambiente. Os erros citam só os nomes das variáveis."""
    env = os.environ if env is None else env
    missing = [name for name in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO") if not env.get(name)]
    if missing:
        raise MailError("variáveis de ambiente ausentes: " + ", ".join(missing))
    try:
        port = int(env.get("SMTP_PORT") or 465)
    except ValueError:
        raise MailError("SMTP_PORT precisa ser um número") from None
    recipients = tuple(addr.strip() for addr in env["EMAIL_TO"].replace(";", ",").split(",") if addr.strip())
    if not recipients:
        raise MailError("EMAIL_TO não tem nenhum destinatário")
    return Settings(
        host=env["SMTP_HOST"].strip(),
        port=port,
        user=env["SMTP_USER"].strip(),
        password=env["SMTP_PASSWORD"],
        sender=(env.get("EMAIL_FROM") or env["SMTP_USER"]).strip(),
        to=recipients,
    )


def build_message(
    settings: Settings, subject: str, text: str, html: str | None = None, inline_image: tuple[str, Path] | None = None
) -> EmailMessage:
    """Monta a mensagem. `inline_image` é (content-id, caminho) e vale só se houver HTML."""
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, settings.sender, ", ".join(settings.to)
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
        if inline_image and inline_image[1].is_file():
            cid, path = inline_image
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            maintype, subtype = mime.split("/", 1)
            message.get_payload()[1].add_related(
                path.read_bytes(), maintype, subtype, cid=f"<{cid}>", disposition="inline", filename=path.name
            )
    return message


ATTEMPTS = 3
RETRY_DELAY = 5.0


def _transient(error: Exception) -> bool:
    """Falhas que valem uma nova tentativa: rede, queda de conexão, resposta temporária (4xx) do servidor."""
    if isinstance(error, (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused)):
        return False
    if isinstance(error, smtplib.SMTPResponseException):
        return 400 <= error.smtp_code < 500
    return isinstance(error, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, OSError))


def send(
    message: EmailMessage,
    settings: Settings,
    smtp_ssl: Callable | None = None,
    smtp: Callable | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Envia o e-mail, tentando de novo (até ATTEMPTS vezes) só quando a falha parece passageira."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return _send_once(message, settings, smtp_ssl, smtp)
        except MailError as error:
            if attempt == ATTEMPTS or not error.transient:
                raise
            print(f"AVISO e-mail: tentativa {attempt} falhou ({error}); tentando de novo")
            sleep(RETRY_DELAY * attempt)


def _send_once(message: EmailMessage, settings: Settings, smtp_ssl: Callable | None, smtp: Callable | None) -> None:
    smtp_ssl, smtp = smtp_ssl or smtplib.SMTP_SSL, smtp or smtplib.SMTP
    context = ssl.create_default_context()
    try:
        if settings.port == 465:
            client = smtp_ssl(settings.host, settings.port, context=context, timeout=30)
        else:
            client = smtp(settings.host, settings.port, timeout=30)
        with client:
            if settings.port != 465:
                client.starttls(context=context)
            client.login(settings.user, settings.password)
            client.send_message(message, to_addrs=list(settings.to))
    except smtplib.SMTPAuthenticationError:
        raise MailError("envio de e-mail falhou: login recusado pelo servidor SMTP") from None
    except (smtplib.SMTPException, OSError) as error:
        failure = MailError(f"envio de e-mail falhou: {type(error).__name__}")
        failure.transient = _transient(error)
        raise failure from None
