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
        caption = messages.greeting_caption(NOW, {"ia": 2, "dados": 0, "dev": 3, "design": 2, "carreira": 1})
        self.assertIn("Bom dia!", caption)
        self.assertIn("8 itens para hoje: IA 2 · Dev 3 · Design 2 · Carreira 1", caption)
        self.assertNotIn("Dados", caption)
        self.assertIn("1 item para hoje", messages.greeting_caption(NOW, {"ia": 1}))
        self.assertIn("não achei novidades", messages.greeting_caption(NOW, {"ia": 0}))

    def test_item_is_escaped_and_linked(self):
        text = messages.format_item(1, item(), NOW)
        self.assertIn('<a href="https://a.example/p?x=1&amp;y=2">Modelo novo &amp; rápido</a>', text)
        self.assertIn("<i>Blog &lt;A&gt; · há 5 h</i>", text)
        self.assertIn("💡 Reduz custo de inferência.", text)

    def test_item_prefers_written_text(self):
        text = messages.format_item(1, item(what="A empresa lançou X.", why="Útil para você."), NOW)
        self.assertIn("A empresa lançou X.", text)
        self.assertIn("💡 Útil para você.", text)
        self.assertNotIn("Reduz custo", text)

    def test_axis_messages_has_title_and_numbered_items(self):
        parts = messages.axis_messages("dev", [item(), item(title="Segundo")], NOW)
        self.assertEqual(len(parts), 1)
        self.assertTrue(parts[0].startswith("<b>💻 Desenvolvimento</b>"))
        self.assertIn("<b>2. <a", parts[0])

    def test_axis_messages_split_under_telegram_limit(self):
        long_items = [item(what="x" * 600, title=f"T{i}") for i in range(20)]
        parts = messages.axis_messages("ia", long_items, NOW)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part), messages.TELEGRAM_LIMIT)
        self.assertIn("(continuação)", parts[1])
        self.assertEqual(sum(part.count("<b>") for part in parts) - len(parts), 20)  # nenhum item perdido


if __name__ == "__main__":
    unittest.main()
