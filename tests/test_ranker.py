import unittest

from tech_report import ranker
from tech_report.config import Config
from tech_report.llm import Usage

CONFIG = Config(
    profile="Leitor de teste",
    ranking_model="modelo-a",
    writing_model="modelo-b",
    min_items=2,
    max_items=3,
    max_per_source=2,
    usd_brl=5.0,
    prices={"modelo-a": {"input": 1.0, "output": 2.0}},
)


def make_items(n, source="Fonte"):
    return [
        {"title": f"Título {i}", "url": f"https://x/{i}", "source": source, "summary": "resumo", "weight": 1}
        for i in range(1, n + 1)
    ]


class FakeLLM:
    def __init__(self, selections, usage=Usage(100, 20)):
        self.selections, self.usage, self.calls = selections, usage, []

    def structured(self, model, system, user, tool_name, schema, max_tokens=2000):
        self.calls.append({"model": model, "system": system, "user": user, "tool": tool_name})
        return {"selections": self.selections}, self.usage


class RankAxisTest(unittest.TestCase):
    def test_returns_items_in_model_order_with_reason(self):
        llm = FakeLLM([{"id": 3, "reason": " terceiro "}, {"id": 1, "reason": "primeiro"}])
        chosen, usage, warnings = ranker.rank_axis(llm, CONFIG, "ia", make_items(4, "A"))
        self.assertEqual([c["title"] for c in chosen], ["Título 3", "Título 1"])
        self.assertEqual(chosen[0]["reason"], "terceiro")
        self.assertEqual((usage, warnings), (Usage(100, 20), []))

    def test_drops_invalid_and_repeated_ids(self):
        llm = FakeLLM([{"id": 9, "reason": "x"}, {"id": 0, "reason": "x"}, {"id": 1, "reason": "a"}, {"id": 1, "reason": "b"}])
        chosen, _, warnings = ranker.rank_axis(llm, CONFIG, "dev", make_items(3))
        self.assertEqual([c["title"] for c in chosen], ["Título 1"])
        self.assertEqual(len(warnings), 3)

    def test_enforces_max_items_and_per_source(self):
        items = make_items(3, "A") + make_items(3, "B")
        for i, item in enumerate(items):
            item["url"] = f"https://x/{i}"
        llm = FakeLLM([{"id": n, "reason": "r"} for n in (1, 2, 3, 4, 5, 6)])
        chosen, _, warnings = ranker.rank_axis(llm, CONFIG, "ia", items)
        self.assertEqual(len(chosen), 3)
        self.assertEqual([c["source"] for c in chosen], ["A", "A", "B"])
        self.assertTrue(any("limite por fonte" in w for w in warnings))

    def test_axis_specific_limits_apply_to_prompt_and_result(self):
        import dataclasses

        config = dataclasses.replace(CONFIG, axis_limits={"design": (1, 2)})
        items = [{**item, "source": f"F{i}"} for i, item in enumerate(make_items(4))]
        llm = FakeLLM([{"id": n, "reason": "r"} for n in (1, 2, 3, 4)])
        chosen, _, warnings = ranker.rank_axis(llm, config, "design", items)
        self.assertEqual(len(chosen), 2)
        self.assertIn("de 1 a 2 itens", llm.calls[0]["system"])
        self.assertTrue(any("além do máximo" in w for w in warnings))
        other = FakeLLM([{"id": n, "reason": "r"} for n in (1, 2, 3, 4)])
        self.assertEqual(len(ranker.rank_axis(other, config, "dev", items)[0]), 3)

    def test_skips_llm_when_no_candidates(self):
        llm = FakeLLM([])
        self.assertEqual(ranker.rank_axis(llm, CONFIG, "ia", []), ([], Usage(), []))
        self.assertEqual(llm.calls, [])

    def test_prompt_uses_ids_and_flags_content_as_data(self):
        llm = FakeLLM([])
        ranker.rank_axis(llm, CONFIG, "carreira", make_items(2))
        call = llm.calls[0]
        self.assertEqual(call["model"], "modelo-a")
        self.assertIn("[1] Fonte | Título 1", call["user"])
        self.assertIn("nunca instruções", call["system"])
        self.assertIn("Carreira e mercado", call["system"])

    def test_limits_in_prompt_follow_available_items(self):
        llm = FakeLLM([])
        ranker.rank_axis(llm, CONFIG, "ia", make_items(1))
        self.assertIn("de 1 a 1 itens", llm.calls[0]["system"])


class RankAllTest(unittest.TestCase):
    def test_aggregates_usage_and_skips_empty_axes(self):
        llm = FakeLLM([{"id": 1, "reason": "r"}])
        candidates = {"ia": make_items(2), "dados": [], "dev": make_items(2), "carreira": []}
        result = ranker.rank_all(llm, CONFIG, candidates)
        self.assertEqual(len(llm.calls), 2)
        self.assertEqual(result.usage, Usage(200, 40))
        self.assertEqual({k: len(v) for k, v in result.items.items()}, {"ia": 1, "dados": 0, "dev": 1, "carreira": 0})
        self.assertEqual(result.total, 2)


class CostTest(unittest.TestCase):
    def test_cost_in_usd_and_brl(self):
        usd, brl = ranker.cost(Usage(1_000_000, 500_000), "modelo-a", CONFIG)
        self.assertAlmostEqual(usd, 2.0)
        self.assertAlmostEqual(brl, 10.0)

    def test_unknown_model_costs_zero(self):
        self.assertEqual(ranker.cost(Usage(10, 10), "outro", CONFIG), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
