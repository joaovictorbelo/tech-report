import unittest
from datetime import datetime, timezone

from tech_report import messages

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # segunda, 7h em Brasília


def item(**over):
    base = {
        "title": "Modelo novo & rápido",
        "url": "https://a.example/p?x=1&y=2",
        "source": "Blog <A>",
        "published": "2026-12-07T05:00:00+00:00",
        "reason": "Reduz custo de inferência.",
    }
    return {**base, **over}


class FormatTest(unittest.TestCase):
    def test_format_date_uses_brasilia_time(self):
        self.assertEqual(messages.format_date(NOW), "Segunda-feira, 7 de dezembro")
        late = datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc)  # ainda domingo em Brasília
        self.assertEqual(messages.format_date(late), "Domingo, 6 de dezembro")

    def test_relative_time(self):
        rel = messages.relative_time
        self.assertEqual(rel("2026-12-07T09:40:00+00:00", NOW), "há menos de 1 h")
        self.assertEqual(rel("2026-12-07T05:00:00+00:00", NOW), "há 5 h")
        self.assertEqual(rel("2026-12-06T08:00:00+00:00", NOW), "há 1 dia")
        self.assertEqual(rel("2026-12-04T08:00:00+00:00", NOW), "há 3 dias")
        self.assertEqual(rel(None, NOW), "")

    def test_greeting_with_and_without_items(self):
        caption = messages.greeting_caption(NOW, {"ia": 2, "dados": 0, "dev": 3, "carreira": 1})
        self.assertIn("Bom dia!", caption)
        self.assertIn("6 itens para hoje: IA 2 · Dev 3 · Carreira 1", caption)
        self.assertNotIn("Dados", caption)
        self.assertIn("1 item para hoje", messages.greeting_caption(NOW, {"ia": 1}))
        self.assertIn("não achei novidades", messages.greeting_caption(NOW, {"ia": 0}))

    def test_item_is_escaped_and_linked(self):
        text = messages.format_item(1, item(), NOW)
        self.assertIn('<a href="https://a.example/p?x=1&amp;y=2">Modelo novo &amp; rápido</a>', text)
        self.assertIn("<i>Blog &lt;A&gt; · há 5 h</i>", text)
        self.assertIn("💡 Reduz custo de inferência.", text)

    def test_axis_message_has_title_and_numbered_items(self):
        text = messages.axis_message("dev", [item(), item(title="Segundo")], NOW)
        self.assertTrue(text.startswith("<b>💻 Desenvolvimento</b>"))
        self.assertIn("<b>2. <a", text)

    def test_axis_message_stays_under_telegram_limit(self):
        long_items = [item(reason="x" * 600, title=f"T{i}") for i in range(20)]
        text = messages.axis_message("ia", long_items, NOW)
        self.assertLessEqual(len(text), messages.TELEGRAM_LIMIT)
        self.assertNotIn("<b>20.", text)


if __name__ == "__main__":
    unittest.main()
