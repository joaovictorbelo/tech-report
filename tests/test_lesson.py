import unittest
from pathlib import Path

from tech_report import email_template, lesson, messages
from tech_report.config import load_config
from tech_report.llm import LLMError, Usage
from tech_report.skills import Link, Skill
from datetime import datetime, timezone

CONFIG = load_config(str(Path(__file__).resolve().parent.parent / "config.yaml"))
SKILL = Skill("s1", "dev", "Cache HTTP", "básico", "Usar Cache-Control.", (Link("MDN", "https://mdn.example/cache"),))
GOOD = {"o_que_e": "Explica.", "por_que_importa": "Importa.", "pratica": ["Passo 1", " ", "Passo 2"], "autoavaliacao": "Por quê?"}


class FakeLLM:
    def __init__(self, data):
        self.data, self.calls = data, []

    def structured(self, model, system, user, tool_name, schema, max_tokens=2000):
        self.calls.append((model, system, user, tool_name))
        return self.data, Usage(10, 5)


class LessonTest(unittest.TestCase):
    def test_writes_lesson_with_writing_model_and_rules(self):
        llm = FakeLLM(GOOD)
        data, usage = lesson.write_lesson(llm, CONFIG, SKILL)
        model, system, user, tool = llm.calls[0]
        self.assertEqual((model, tool), (CONFIG.writing_model, lesson.TOOL_NAME))
        self.assertIn("não invente links", system.lower())
        self.assertIn("Cache HTTP", user)
        self.assertEqual(data["steps"], ["Passo 1", "Passo 2"])
        self.assertEqual(usage.input_tokens, 10)

    def test_caps_steps(self):
        data, _ = lesson.write_lesson(FakeLLM({**GOOD, "pratica": [f"p{i}" for i in range(9)]}), CONFIG, SKILL)
        self.assertEqual(len(data["steps"]), lesson.MAX_STEPS)

    def test_rejects_lesson_without_content(self):
        for bad in ({**GOOD, "pratica": []}, {**GOOD, "o_que_e": ""}, {}):
            with self.assertRaises(LLMError):
                lesson.write_lesson(FakeLLM(bad), CONFIG, SKILL)


class RenderTest(unittest.TestCase):
    skill = {"id": "s1", "area": "dev", "name": "Cache <HTTP>", "level": "básico", "what": "Explica & mostra.",
             "why": "Importa.", "steps": ["Passo 1", "Passo 2"], "check": "Por quê?",
             "links": [{"title": "MDN", "url": "https://mdn.example/c?a=1&b=2"}]}
    now = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)

    def test_email_has_skill_section_escaped(self):
        r = email_template.render({"ia": []}, self.now, None, self.skill)
        self.assertIn("Habilidade do dia", r.html)
        self.assertIn("Cache &lt;HTTP&gt;", r.html)
        self.assertIn("Explica &amp; mostra.", r.html)
        self.assertIn('href="https://mdn.example/c?a=1&amp;b=2"', r.html)
        self.assertIn("HABILIDADE DO DIA", r.text)
        self.assertIn("2. Passo 2", r.text)
        self.assertNotIn("Habilidade do dia", email_template.render({"ia": []}, self.now).html)

    def test_telegram_message(self):
        text = messages.skill_message(self.skill)
        self.assertTrue(text.startswith("🎯 <b>Habilidade do dia: Cache &lt;HTTP&gt;</b>"))
        self.assertIn("1. Passo 1", text)
        self.assertIn("<b>Teste-se:</b> Por quê?", text)
        self.assertIn('<a href="https://mdn.example/c?a=1&amp;b=2">MDN</a>', text)


if __name__ == "__main__":
    unittest.main()
