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
    def test_rank_writes_json_with_cost_and_notifies(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as folder:
            cand, out = Path(folder) / "c.json", Path(folder) / "r.json"
            cand.write_text(json.dumps(CANDIDATES), encoding="utf-8")
            sent, greetings = [], []
            with mock.patch.object(main, "AnthropicLLM", FakeLLM), mock.patch.object(
                main, "_send", side_effect=lambda text, parse_mode=None: sent.append(text)
            ), mock.patch.object(
                main, "_send_greeting", side_effect=lambda image, caption: greetings.append((image, caption))
            ):
                code = main.main(
                    ["rank", "--config", str(root / "config.yaml"), "--candidates", str(cand), "--out", str(out), "--notify"]
                )
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(data["items"]["ia"][0]["title"], "Outro")
        self.assertEqual(data["items"]["ia"][0]["reason"], "Importa porque sim.")
        self.assertEqual((data["cost"]["input_tokens"], data["cost"]["output_tokens"]), (1000, 100))
        self.assertGreater(data["cost"]["usd"], 0)
        self.assertEqual(len(greetings), 1)
        self.assertIn("Bom dia!", greetings[0][1])
        self.assertTrue(greetings[0][0].endswith(".png"))
        self.assertEqual(len(sent), 1)  # só o eixo "ia" tem itens
        self.assertIn('href="https://a.example/2"', sent[0])
        self.assertIn("Importa porque sim.", sent[0])

    def test_missing_api_key_fails_cleanly(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as folder:
            cand = Path(folder) / "c.json"
            cand.write_text(json.dumps(CANDIDATES), encoding="utf-8")
            with mock.patch.dict("os.environ", {}, clear=True):
                code = main.main(["rank", "--config", str(root / "config.yaml"), "--candidates", str(cand), "--out", str(Path(folder) / "r.json")])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
