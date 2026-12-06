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
            sent, greetings = [], []
            with mock.patch.object(main, "AnthropicLLM", WriterLLM), mock.patch.object(
                main.article, "fetch_articles", return_value=["Texto do artigo vivo.", None]
            ), mock.patch.object(
                main, "_send", side_effect=lambda text, parse_mode=None: sent.append(text)
            ), mock.patch.object(
                main, "_send_greeting", side_effect=lambda image, caption: greetings.append((image, caption))
            ):
                code = main.main(
                    ["write", "--config", str(root / "config.yaml"), "--ranked", str(ranked), "--out", str(out), "--notify"]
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


if __name__ == "__main__":
    unittest.main()
