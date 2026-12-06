import smtplib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tech_report import email_template, mailer

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
ENV = {"SMTP_HOST": "smtp.x.com", "SMTP_USER": "eu@x.com", "SMTP_PASSWORD": "senha-secreta", "EMAIL_TO": "a@x.com; b@x.com"}


def item(**over):
    base = {"title": "Modelo <novo> & rápido", "url": "https://a.example/p?x=1&y=2", "source": "Blog", "published": "2026-12-07T05:00:00+00:00", "reason": "Motivo do ranking."}
    return {**base, **over}


class TemplateTest(unittest.TestCase):
    def test_renders_subject_sections_and_escapes(self):
        r = email_template.render({"ia": [item(what="Fato <b>.", why="Importa.")], "dados": [], "dev": [item(title="Dev")]}, NOW, 0.5)
        self.assertEqual(r.subject, "Tech Report · Segunda-feira, 7 de dezembro · 2 itens")
        self.assertIn("IA aplicada", r.html)
        self.assertIn("Desenvolvimento", r.html)
        self.assertNotIn("Dados e ML", r.html)
        self.assertIn("Modelo &lt;novo&gt; &amp; rápido", r.html)
        self.assertIn("Fato &lt;b&gt;.", r.html)
        self.assertIn('href="https://a.example/p?x=1&amp;y=2"', r.html)
        self.assertIn("cid:mascot", r.html)
        self.assertIn("R$ 0,50", r.html)
        self.assertNotIn("<b>.", r.html)

    def test_item_without_written_text_uses_ranking_reason(self):
        r = email_template.render({"ia": [item()]}, NOW)
        self.assertIn("Motivo do ranking.", r.html)
        self.assertIn("-> Motivo do ranking.", r.text)

    def test_empty_day(self):
        r = email_template.render({"ia": []}, NOW)
        self.assertIn("sem novidades", r.subject)
        self.assertIn("não achei novidades", r.html)

    def test_plain_text_has_links_and_numbers(self):
        r = email_template.render({"ia": [item(what="Fato."), item(title="Segundo")]}, NOW)
        self.assertIn("1. Modelo <novo> & rápido", r.text)
        self.assertIn("2. Segundo", r.text)
        self.assertIn("https://a.example/p?x=1&y=2", r.text)


class SettingsTest(unittest.TestCase):
    def test_reads_env_with_defaults_and_multiple_recipients(self):
        s = mailer.settings_from_env(ENV)
        self.assertEqual((s.port, s.sender, s.to), (465, "eu@x.com", ("a@x.com", "b@x.com")))

    def test_missing_variables_are_named_without_values(self):
        with self.assertRaisesRegex(mailer.MailError, "SMTP_PASSWORD, EMAIL_TO"):
            mailer.settings_from_env({"SMTP_HOST": "h", "SMTP_USER": "u"})

    def test_bad_port(self):
        with self.assertRaisesRegex(mailer.MailError, "SMTP_PORT"):
            mailer.settings_from_env({**ENV, "SMTP_PORT": "abc"})


class SendTest(unittest.TestCase):
    def setUp(self):
        self.settings = mailer.settings_from_env(ENV)

    def test_message_has_text_html_and_inline_image(self):
        with tempfile.TemporaryDirectory() as folder:
            image = Path(folder) / "m.png"
            image.write_bytes(b"\x89PNG fake")
            message = mailer.build_message(self.settings, "Assunto", "texto", "<p>html</p>", ("mascot@tech-report", image))
        kinds = [part.get_content_type() for part in message.walk()]
        self.assertIn("text/plain", kinds)
        self.assertIn("text/html", kinds)
        self.assertIn("image/png", kinds)
        self.assertEqual(message["To"], "a@x.com, b@x.com")
        self.assertIn("<mascot@tech-report>", [part["Content-ID"] for part in message.walk()])
        image_part = next(part for part in message.walk() if part.get_content_type() == "image/png")
        self.assertEqual(image_part.get_content_disposition(), "inline")
        self.assertEqual(image_part.get_filename(), "m.png")

    def test_missing_image_is_ignored(self):
        message = mailer.build_message(self.settings, "A", "t", "<p>h</p>", ("mascot", Path("/nao/existe.png")))
        self.assertNotIn("image/png", [part.get_content_type() for part in message.walk()])

    def test_ssl_on_465_logs_in_and_sends_to_all(self):
        calls = []

        class Client:
            def __init__(self, host, port, **kw):
                calls.append(("open", host, port))

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def login(self, user, password):
                calls.append(("login", user))

            def send_message(self, message, to_addrs):
                calls.append(("send", to_addrs))

        mailer.send(mailer.build_message(self.settings, "A", "t"), self.settings, smtp_ssl=Client)
        self.assertEqual(calls, [("open", "smtp.x.com", 465), ("login", "eu@x.com"), ("send", ["a@x.com", "b@x.com"])])

    def test_starttls_on_other_ports(self):
        steps = []

        class Client:
            def __init__(self, host, port, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def starttls(self, context=None):
                steps.append("starttls")

            def login(self, *a):
                steps.append("login")

            def send_message(self, *a, **k):
                steps.append("send")

        settings = mailer.settings_from_env({**ENV, "SMTP_PORT": "587"})
        mailer.send(mailer.build_message(settings, "A", "t"), settings, smtp=Client)
        self.assertEqual(steps, ["starttls", "login", "send"])

    def test_errors_never_leak_the_password(self):
        class Bad:
            def __init__(self, *a, **k):
                raise smtplib.SMTPAuthenticationError(535, b"senha-secreta recusada")

        with self.assertRaises(mailer.MailError) as ctx:
            mailer.send(mailer.build_message(self.settings, "A", "t"), self.settings, smtp_ssl=Bad)
        self.assertNotIn("senha-secreta", str(ctx.exception))
        self.assertIn("login recusado", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
