import tempfile
import unittest
from pathlib import Path

from tech_report.config import ConfigError, load_config

VALID = """
profile: Leitor de teste
models: {ranking: modelo-a, writing: modelo-b}
ranking: {min_items: 2, max_items: 4, max_per_source: 1}
costs:
  usd_brl: 5.0
  prices_per_million_tokens:
    modelo-a: {input: 1.0, output: 2.0}
"""


def load(text: str):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "config.yaml"
        path.write_text(text, encoding="utf-8")
        return load_config(path)


class LoadConfigTest(unittest.TestCase):
    def test_loads_valid_config(self):
        config = load(VALID)
        self.assertEqual((config.ranking_model, config.writing_model), ("modelo-a", "modelo-b"))
        self.assertEqual((config.min_items, config.max_items, config.max_per_source), (2, 4, 1))
        self.assertEqual(config.prices["modelo-a"], {"input": 1.0, "output": 2.0})

    def test_collect_and_telegram_defaults_and_overrides(self):
        default = load(VALID)
        self.assertEqual((default.window_hours, default.per_source), (48, 5))
        custom = load(VALID + "collect: {window_hours: 72, per_source: 3}\ntelegram: {greeting_image: a/b.png}\n")
        self.assertEqual((custom.window_hours, custom.per_source, custom.greeting_image), (72, 3, "a/b.png"))
        writing = load(VALID + "writing: {words_per_item: 100, content_chars: 3000}\n")
        self.assertEqual((writing.words_per_item, writing.content_chars), (100, 3000))
        self.assertEqual((load(VALID).words_per_item, load(VALID).content_chars), (150, 5000))
        self.assertEqual(load(VALID).channels, ("telegram",))
        self.assertEqual(load(VALID).limits("design"), (2, 4))
        scoped = load(VALID.replace("max_per_source: 1}", "max_per_source: 1, axis_limits: {design: {min_items: 1, max_items: 3}}}"))
        self.assertEqual((scoped.limits("design"), scoped.limits("ia")), ((1, 3), (2, 4)))
        for bad in ("{sonhos: {min_items: 1, max_items: 2}}", "{design: {min_items: 5, max_items: 2}}", "{design: {min_items: 1}}", "{design: 3}"):
            with self.assertRaises(ConfigError):
                load(VALID.replace("max_per_source: 1}", f"max_per_source: 1, axis_limits: {bad}}}"))
        self.assertEqual(load(VALID + "delivery: {channels: [email, telegram, email]}\n").channels, ("email", "telegram"))
        for bad in ("[]", "[sms]", "email"):
            with self.assertRaises(ConfigError):
                load(VALID + f"delivery: {{channels: {bad}}}\n")

    def test_rejects_min_greater_than_max(self):
        with self.assertRaisesRegex(ConfigError, "min_items"):
            load(VALID.replace("min_items: 2, max_items: 4", "min_items: 9, max_items: 4"))

    def test_rejects_missing_profile(self):
        with self.assertRaisesRegex(ConfigError, "profile"):
            load(VALID.replace("profile: Leitor de teste", ""))

    def test_rejects_bad_price(self):
        with self.assertRaisesRegex(ConfigError, "preço"):
            load(VALID.replace("{input: 1.0, output: 2.0}", "{input: 1.0}"))

    def test_shipped_config_is_valid(self):
        root = Path(__file__).resolve().parent.parent
        config = load_config(root / "config.yaml")
        self.assertIn(config.ranking_model, config.prices)
        self.assertIn(config.writing_model, config.prices)


if __name__ == "__main__":
    unittest.main()
