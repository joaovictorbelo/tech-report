import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_main_rank import RANKED, CANDIDATES

from tech_report import main
from tech_report.llm import LLMError, Usage

ROOT = Path(__file__).resolve().parent.parent
LESSON = {"o_que_e": "Explica.", "por_que_importa": "Importa.", "pratica": ["Passo 1", "Passo 2"], "autoavaliacao": "Por quê?"}


class RoutingLLM:
    def __init__(self, lesson=LESSON, fail_lesson=False):
        self.lesson, self.fail_lesson = lesson, fail_lesson

    def __call__(self):
        return self

    def structured(self, model, system, user, tool_name, schema, max_tokens=2000):
        if tool_name == "registrar_licao":
            if self.fail_lesson:
                raise LLMError("API da Anthropic falhou: HTTP 500")
            return self.lesson, Usage(500, 300)
        return {"items": [{"id": 1, "o_que_aconteceu": "Fato.", "por_que_importa": "Motivo."}]}, Usage(2000, 300)


def run_write(folder, llm, history_data=None, extra=()):
    ranked, out, hist = Path(folder) / "r.json", Path(folder) / "w.json", Path(folder) / "h.json"
    ranked.write_text(json.dumps(RANKED), encoding="utf-8")
    if history_data is not None:
        hist.write_text(json.dumps(history_data), encoding="utf-8")
    config = Path(folder) / "c.yaml"
    config.write_text((ROOT / "config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    with mock.patch.object(main, "AnthropicLLM", llm), mock.patch.object(
        main.article, "fetch_articles", side_effect=lambda urls, max_chars=0: ["Texto." for _ in urls]
    ), mock.patch.object(main, "_notify_email") as email:
        code = main.main(
            ["write", "--config", str(config), "--ranked", str(ranked), "--out", str(out), "--history", str(hist),
             "--skills", str(ROOT / "skills.yaml"), "--notify", *extra]
        )
    data = json.loads(out.read_text(encoding="utf-8"))
    saved = json.loads(hist.read_text(encoding="utf-8")) if hist.exists() else None
    return code, data, saved, email


class WriteWithSkillTest(unittest.TestCase):
    def test_writes_skill_notifies_and_records_history(self):
        with tempfile.TemporaryDirectory() as folder:
            code, data, saved, email = run_write(folder, RoutingLLM())
        self.assertEqual(code, 0)
        self.assertEqual(data["skill"]["id"], "prompt-basics")  # primeira habilidade da primeira área
        self.assertEqual(data["skill"]["steps"], ["Passo 1", "Passo 2"])
        self.assertEqual(email.call_args.args[4]["id"], "prompt-basics")
        self.assertEqual([s["id"] for s in saved["skills"]], ["prompt-basics"])
        self.assertEqual({i["url"] for i in saved["items"]}, {"https://a.example/ok", "https://a.example/gone"})
        self.assertEqual(data["cost"]["output_tokens"], 600)  # 300 dos itens + 300 da lição

    def test_failed_lesson_does_not_block_the_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            code, data, saved, email = run_write(folder, RoutingLLM(fail_lesson=True))
        self.assertEqual(code, 0)
        self.assertIsNone(data["skill"])
        self.assertTrue(any("habilidade do dia indisponível" in w for w in data["warnings"]))
        email.assert_called_once()
        self.assertEqual(saved["skills"], [])

    def test_gone_skill_links_are_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            ranked = Path(folder) / "r.json"
            ranked.write_text(json.dumps(RANKED), encoding="utf-8")
            fetched = []

            def fake(urls, max_chars=0):
                fetched.append(urls)
                return [None if "docs.claude.com" in u else "ok" for u in urls]

            with mock.patch.object(main, "AnthropicLLM", RoutingLLM()), mock.patch.object(
                main.article, "fetch_articles", side_effect=fake
            ):
                main.main(["write", "--config", str(ROOT / "config.yaml"), "--ranked", str(ranked), "--out", str(Path(folder) / "w.json"),
                           "--history", str(Path(folder) / "h.json"), "--skills", str(ROOT / "skills.yaml")])
            data = json.loads((Path(folder) / "w.json").read_text(encoding="utf-8"))
        self.assertEqual(data["skill"]["links"], [])
        self.assertTrue(any("link(s) removido(s)" in w for w in data["warnings"]))

    def test_second_run_same_day_keeps_skill_and_does_not_duplicate_history(self):
        with tempfile.TemporaryDirectory() as folder:
            _, first, saved, _ = run_write(folder, RoutingLLM())
            _, second, saved2, _ = run_write(folder, RoutingLLM(), history_data=saved)
        self.assertEqual(first["skill"]["id"], second["skill"]["id"])
        self.assertEqual(len(saved2["skills"]), 1)
        self.assertEqual(len(saved2["items"]), len(saved["items"]))

    def test_next_day_picks_next_area(self):
        yesterday = {"version": 1, "skills": [{"id": "prompt-basics", "date": "2000-01-01"}], "items": []}
        with tempfile.TemporaryDirectory() as folder:
            _, data, saved, _ = run_write(folder, RoutingLLM(), history_data=yesterday)
        self.assertEqual(data["skill"]["area"], "dados")
        self.assertEqual(len(saved["skills"]), 2)

    def test_no_history_written_when_no_channel_delivers(self):
        with tempfile.TemporaryDirectory() as folder:
            ranked, hist = Path(folder) / "r.json", Path(folder) / "h.json"
            ranked.write_text(json.dumps(RANKED), encoding="utf-8")
            with mock.patch.object(main, "AnthropicLLM", RoutingLLM()), mock.patch.object(
                main.article, "fetch_articles", side_effect=lambda urls, max_chars=0: ["t"] * len(urls)
            ), mock.patch.object(main, "_notify_email", side_effect=main.mailer.MailError("login recusado")):
                code = main.main(["write", "--config", str(ROOT / "config.yaml"), "--ranked", str(ranked), "--out", str(Path(folder) / "w.json"),
                                  "--history", str(hist), "--skills", str(ROOT / "skills.yaml"), "--notify"])
            self.assertEqual(code, 1)
            self.assertFalse(hist.exists())


class CollectDedupeTest(unittest.TestCase):
    def test_drop_already_sent_removes_yesterdays_links(self):
        from datetime import datetime, timezone

        now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            cand, hist = Path(folder) / "c.json", Path(folder) / "h.json"
            cand.write_text(json.dumps(CANDIDATES), encoding="utf-8")
            self.assertEqual(main._drop_already_sent(cand, str(Path(folder) / "nao-existe.json"), now), 0)
            hist.write_text(json.dumps({"skills": [], "items": [{"url": "https://a.example/1", "date": "2026-12-06"}]}), encoding="utf-8")
            removed = main._drop_already_sent(cand, str(hist), now)
            left = json.loads(cand.read_text(encoding="utf-8"))["items"]["ia"]
        self.assertEqual(removed, 1)
        self.assertEqual([i["url"] for i in left], ["https://a.example/2"])


if __name__ == "__main__":
    unittest.main()


class WriteWithSiteTest(unittest.TestCase):
    def test_site_flag_builds_pages_and_links_the_email(self):
        with tempfile.TemporaryDirectory() as folder:
            docs = Path(folder) / "docs"
            code, data, saved, email = run_write(folder, RoutingLLM(), extra=("--site", "--docs", str(docs)))
            index = (docs / "index.html").read_text(encoding="utf-8")
            data_files = [p.name for p in (docs / "data").glob("*.json")]
            stored = json.loads(next((docs / "data").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(len(data_files), 1)
        page_url = email.call_args.args[5]
        self.assertTrue(page_url.startswith("https://") and page_url.endswith(f"/edicoes/{data_files[0][:-5]}.html"))
        self.assertIn("Bom dia", index)
        self.assertNotIn("content", json.dumps(stored))  # texto de artigo nunca vai para o repositório público
        self.assertNotIn("cost", stored)

    def test_without_site_flag_email_has_no_link(self):
        with tempfile.TemporaryDirectory() as folder:
            code, _, _, email = run_write(folder, RoutingLLM())
        self.assertEqual(code, 0)
        self.assertIsNone(email.call_args.args[5])
