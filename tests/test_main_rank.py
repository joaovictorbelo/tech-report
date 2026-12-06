import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tech_report import main
from tech_report.llm import Usage

CANDIDATES = {
    "items": {
        "ia": [
            {"title": "Modelo novo", "url": "https://a.example/1", "source": "A", "summary": "s", "weight": 3, "published": None},
            {"title": "Outro", "url": "https://a.example/2", "source": "B", "summary": "s", "weight": 1, "published": None},
        ],
        "dados": [],
        "dev": [],
        "carreira": [],
    }
}


class FakeLLM:
    def structured(self, model, system, user, tool_name, schema, max_tokens=2000):
        return {"selections": [{"id": 2, "reason": "Importa porque sim."}]}, Usage(1000, 100)


class RankCommandTest(unittest.TestCase):
    def test_rank_writes_json_with_cost(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as folder:
            cand, out = Path(folder) / "c.json", Path(folder) / "r.json"
            cand.write_text(json.dumps(CANDIDATES), encoding="utf-8")
            with mock.patch.object(main, "AnthropicLLM", FakeLLM):
                code = main.main(["rank", "--config", str(root / "config.yaml"), "--candidates", str(cand), "--out", str(out)])
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(data["items"]["ia"][0]["title"], "Outro")
        self.assertEqual(data["items"]["ia"][0]["reason"], "Importa porque sim.")
        self.assertEqual((data["cost"]["input_tokens"], data["cost"]["output_tokens"]), (1000, 100))
        self.assertGreater(data["cost"]["usd"], 0)

    def test_missing_api_key_fails_cleanly(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as folder:
            cand = Path(folder) / "c.json"
            cand.write_text(json.dumps(CANDIDATES), encoding="utf-8")
            with mock.patch.dict("os.environ", {}, clear=True):
                code = main.main(["rank", "--config", str(root / "config.yaml"), "--candidates", str(cand), "--out", str(Path(folder) / "r.json")])
        self.assertEqual(code, 1)


RANKED = {
    "items": {
        "ia": [
            {"title": "Vivo", "url": "https://a.example/ok", "source": "A", "summary": "s", "published": None, "reason": "r1"},
            {"title": "Morto", "url": "https://a.example/gone", "source": "B", "summary": "s", "published": None, "reason": "r2"},
        ],
        "dados": [],
        "dev": [],
        "carreira": [],
    },
    "cost": {"brl": 0.007},
    "warnings": [],
}


class WriterLLM:
    prompts = []

    def structured(self, model, system, user, tool_name, schema, max_tokens=2000):
        WriterLLM.prompts.append(user)
        return {"items": [{"id": 1, "o_que_aconteceu": "Fato escrito.", "por_que_importa": "Motivo escrito."}]}, Usage(2000, 300)


class WriteCommandTest(unittest.TestCase):
    def test_write_drops_gone_links_writes_json_and_notifies(self):
        root = Path(__file__).resolve().parent.parent
        WriterLLM.prompts = []
        with tempfile.TemporaryDirectory() as folder:
            ranked, out = Path(folder) / "r.json", Path(folder) / "w.json"
            ranked.write_text(json.dumps(RANKED), encoding="utf-8")
            config = Path(folder) / "config.yaml"
            config.write_text(
                (root / "config.yaml").read_text(encoding="utf-8").replace("channels: [email]", "channels: [telegram]"),
                encoding="utf-8",
            )
            sent, greetings = [], []
            with mock.patch.object(main, "AnthropicLLM", WriterLLM), mock.patch.object(
                main.article, "fetch_articles", return_value=["Texto do artigo vivo.", None]
            ), mock.patch.object(
                main, "_send", side_effect=lambda text, parse_mode=None: sent.append(text)
            ), mock.patch.object(
                main, "_send_greeting", side_effect=lambda image, caption: greetings.append((image, caption))
            ):
                code = main.main(
                    ["write", "--config", str(config), "--ranked", str(ranked), "--out", str(out), "--notify", "--history", str(Path(folder) / "h.json"), "--skills", str(root / "skills.yaml")]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(len(data["items"]["ia"]), 1)
        self.assertEqual(data["items"]["ia"][0]["what"], "Fato escrito.")
        self.assertNotIn("content", data["items"]["ia"][0])
        self.assertIn("Texto do artigo vivo.", WriterLLM.prompts[0])
        self.assertNotIn("a.example/gone", WriterLLM.prompts[0])
        self.assertTrue(any("link removido" in w for w in data["warnings"]))
        self.assertAlmostEqual(data["cost"]["total_brl"], data["cost"]["brl"] + 0.007, places=4)
        self.assertEqual(len(greetings), 1)
        self.assertIn("1 item para hoje", greetings[0][1])
        self.assertEqual(len(sent), 1)
        self.assertIn("Fato escrito.", sent[0])


class EmailDeliveryTest(unittest.TestCase):
    def _run(self, channels, email_effect=None, telegram_effect=None):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as folder:
            ranked, out, config = Path(folder) / "r.json", Path(folder) / "w.json", Path(folder) / "c.yaml"
            ranked.write_text(json.dumps(RANKED), encoding="utf-8")
            config.write_text(
                (root / "config.yaml").read_text(encoding="utf-8").replace("channels: [email]", f"channels: {channels}"),
                encoding="utf-8",
            )
            with mock.patch.object(main, "AnthropicLLM", WriterLLM), mock.patch.object(
                main.article, "fetch_articles", return_value=["Texto.", "Texto."]
            ), mock.patch.object(main, "_notify_email", side_effect=email_effect) as email, mock.patch.object(
                main, "_notify_telegram", side_effect=telegram_effect
            ) as tele:
                code = main.main(["write", "--config", str(config), "--ranked", str(ranked), "--out", str(out), "--notify", "--history", str(Path(folder) / "h.json"), "--skills", str(root / "skills.yaml")])
        return code, email, tele

    def test_email_only_does_not_touch_telegram(self):
        code, email, tele = self._run("[email]")
        self.assertEqual(code, 0)
        email.assert_called_once()
        tele.assert_not_called()

    def test_one_failing_channel_does_not_block_the_other(self):
        code, email, tele = self._run("[email, telegram]", telegram_effect=main.telegram.TelegramError("sendMessage falhou: HTTP 401"))
        self.assertEqual(code, 0)
        email.assert_called_once()
        tele.assert_called_once()

    def test_fails_when_no_channel_delivers(self):
        code, _, _ = self._run("[email]", email_effect=main.mailer.MailError("login recusado"))
        self.assertEqual(code, 1)


class PreviewAndAlertTest(unittest.TestCase):
    def test_preview_writes_html_and_text(self):
        with tempfile.TemporaryDirectory() as folder:
            written, out = Path(folder) / "w.json", Path(folder) / "e.html"
            written.write_text(json.dumps({"items": {"ia": [{**RANKED["items"]["ia"][0], "what": "Fato.", "why": "Motivo."}]}, "cost": {"total_brl": 0.5}}), encoding="utf-8")
            code = main.main(["preview", "--written", str(written), "--out", str(out)])
            html, text = out.read_text(encoding="utf-8"), out.with_suffix(".txt").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("Fato.", html)
        self.assertNotIn("cid:", html)
        self.assertIn("Motivo.", text)

    def test_alert_goes_to_email_channel(self):
        sent = []
        env = {"SMTP_HOST": "h", "SMTP_USER": "u@x.com", "SMTP_PASSWORD": "p", "EMAIL_TO": "a@x.com", "GITHUB_RUN_ID": "9"}
        with mock.patch.dict("os.environ", env, clear=True), mock.patch.object(
            main.mailer, "send", side_effect=lambda message, settings: sent.append(message)
        ), mock.patch.object(main, "_channels_for_alert", return_value=("email",)):
            code = main.main(["alert"])
        self.assertEqual(code, 0)
        self.assertIn("falhou", sent[0]["Subject"])
        self.assertIn("actions/runs/9", sent[0].get_content())


if __name__ == "__main__":
    unittest.main()
