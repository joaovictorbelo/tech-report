import tempfile
import unittest
from pathlib import Path

from tech_report.sources import SourcesError, load_sources


def load(text: str, **kwargs):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sources.yaml"
        path.write_text(text, encoding="utf-8")
        return load_sources(path, **kwargs)


class LoadSourcesTest(unittest.TestCase):
    def test_loads_valid_sources_with_defaults(self):
        sources = load('sources:\n  - {name: A, url: "https://a.example/feed", axis: ia}\n')
        self.assertEqual(len(sources), 1)
        self.assertEqual((sources[0].weight, sources[0].active), (1, True))

    def test_skips_inactive_unless_asked(self):
        text = (
            "sources:\n"
            '  - {name: A, url: "https://a.example/feed", axis: ia}\n'
            '  - {name: B, url: "https://b.example/feed", axis: dev, active: false}\n'
        )
        self.assertEqual([s.name for s in load(text)], ["A"])
        self.assertEqual([s.name for s in load(text, only_active=False)], ["A", "B"])

    def test_rejects_unknown_axis(self):
        with self.assertRaisesRegex(SourcesError, "axis"):
            load('sources:\n  - {name: A, url: "https://a.example/f", axis: moda}\n')

    def test_rejects_missing_field(self):
        with self.assertRaisesRegex(SourcesError, "url"):
            load("sources:\n  - {name: A, axis: ia}\n")

    def test_rejects_non_http_url(self):
        with self.assertRaisesRegex(SourcesError, "http"):
            load('sources:\n  - {name: A, url: "ftp://a.example/f", axis: ia}\n')

    def test_rejects_invalid_weight(self):
        with self.assertRaisesRegex(SourcesError, "weight"):
            load('sources:\n  - {name: A, url: "https://a.example/f", axis: ia, weight: 9}\n')

    def test_rejects_duplicate_url(self):
        text = (
            "sources:\n"
            '  - {name: A, url: "https://a.example/f", axis: ia}\n'
            '  - {name: B, url: "https://a.example/f", axis: dev}\n'
        )
        with self.assertRaisesRegex(SourcesError, "repetida"):
            load(text)

    def test_rejects_file_without_sources_list(self):
        with self.assertRaisesRegex(SourcesError, "sources"):
            load("outra_coisa: 1\n")

    def test_shipped_sources_file_is_valid(self):
        root = Path(__file__).resolve().parent.parent
        sources = load_sources(root / "sources.yaml", only_active=False)
        self.assertGreater(len(sources), 0)


if __name__ == "__main__":
    unittest.main()
