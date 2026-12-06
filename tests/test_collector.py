import unittest
from datetime import datetime, timezone

from tech_report import collector
from tech_report.collector import FeedError, Item
from tech_report.sources import Source

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)

RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Blog</title>
  <item><title>Novo modelo &amp; benchmarks</title><link>https://a.example/post-1/?utm_source=rss</link>
    <pubDate>Sat, 05 Dec 2026 12:00:00 GMT</pubDate>
    <description>&lt;p&gt;Resumo &lt;b&gt;do&lt;/b&gt; post&lt;/p&gt;</description></item>
  <item><title>Post antigo</title><link>https://a.example/post-0</link>
    <pubDate>Mon, 30 Nov 2026 12:00:00 GMT</pubDate></item>
  <item><title>Sem data</title><link>https://a.example/sem-data</link></item>
  <item><title>Sem link</title></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
  <entry><title>Entrada atom</title><link href="https://b.example/e1"/>
    <updated>2026-12-06T08:00:00Z</updated><summary>Texto</summary></entry>
</feed>"""

SRC_A = Source("A", "https://a.example/feed", "ia", 3)
SRC_B = Source("B", "https://b.example/feed", "dev", 1)


def item(title, url, source="A", weight=1, hour=9, day=6):
    return Item(title, url, source, "ia", weight, datetime(2026, 12, day, hour, tzinfo=timezone.utc), "")


class HelpersTest(unittest.TestCase):
    def test_canonical_url_drops_tracking_fragment_and_trailing_slash(self):
        url = "HTTPS://Example.com/a/?utm_source=x&b=2&a=1#frag"
        self.assertEqual(collector.canonical_url(url), "https://example.com/a?a=1&b=2")

    def test_canonical_url_keeps_root(self):
        self.assertEqual(collector.canonical_url("https://example.com"), "https://example.com/")

    def test_normalize_title_ignores_case_and_punctuation(self):
        self.assertEqual(collector.normalize_title("Olá,  Mundo!"), collector.normalize_title("olá mundo"))

    def test_clean_summary_strips_html_and_truncates(self):
        self.assertEqual(collector.clean_summary("<p>a &amp; <b>b</b></p>"), "a & b")
        long_text = collector.clean_summary("palavra " * 200)
        self.assertLessEqual(len(long_text), collector.SUMMARY_LIMIT + 1)
        self.assertTrue(long_text.endswith("…"))


class ParseFeedTest(unittest.TestCase):
    def test_parses_rss_and_skips_entries_without_link(self):
        items = collector.parse_feed(RSS, SRC_A)
        self.assertEqual([i.title for i in items], ["Novo modelo & benchmarks", "Post antigo", "Sem data"])
        first = items[0]
        self.assertEqual((first.source, first.axis, first.weight), ("A", "ia", 3))
        self.assertEqual(first.published, datetime(2026, 12, 5, 12, tzinfo=timezone.utc))
        self.assertEqual(first.summary, "Resumo do post")
        self.assertIsNone(items[2].published)

    def test_parses_atom(self):
        (entry,) = collector.parse_feed(ATOM, SRC_B)
        self.assertEqual(entry.url, "https://b.example/e1")
        self.assertEqual(entry.published, datetime(2026, 12, 6, 8, tzinfo=timezone.utc))

    def test_rejects_non_feed_content(self):
        with self.assertRaises(FeedError):
            collector.parse_feed(b"<html><body>nao e feed</body></html>", SRC_A)


class FilterTest(unittest.TestCase):
    def test_within_window_drops_old_future_and_undated(self):
        items = [
            item("novo", "https://x/1", day=6, hour=9),
            item("velho", "https://x/2", day=4),
            item("futuro", "https://x/3", day=7),
            Item("sem data", "https://x/4", "A", "ia", 1, None, ""),
        ]
        self.assertEqual([i.title for i in collector.within_window(items, NOW)], ["novo"])

    def test_dedupe_by_canonical_url_keeps_higher_weight(self):
        items = [
            item("Mesmo post", "https://x/p/?utm_source=a", weight=1),
            item("Mesmo post (reproduzido)", "https://x/p", weight=3),
        ]
        (kept,) = collector.dedupe(items)
        self.assertEqual(kept.weight, 3)

    def test_dedupe_by_normalized_title(self):
        items = [item("Olá, Mundo!", "https://x/1"), item("olá mundo", "https://y/2")]
        self.assertEqual(len(collector.dedupe(items)), 1)

    def test_cap_per_source_keeps_most_recent(self):
        items = [item(f"t{h}", f"https://x/{h}", hour=h) for h in (1, 5, 9)]
        kept = collector.cap_per_source(items, 2)
        self.assertEqual(sorted(i.title for i in kept), ["t5", "t9"])


class CollectTest(unittest.TestCase):
    def fetcher(self, url):
        if url == SRC_A.url:
            return RSS
        if url == SRC_B.url:
            raise FeedError("HTTP 404")
        raise AssertionError(url)

    def test_retries_once_after_a_transient_failure(self):
        calls = []

        def flaky(url):
            calls.append(url)
            if len(calls) == 1:
                raise FeedError("HTTP 503")
            return RSS

        result = collector.collect([SRC_A], fetcher=flaky, now=NOW, retry_delay=0)
        self.assertEqual(result.errors, [])
        self.assertEqual((len(calls), result.total), (2, 1))

    def test_collects_by_axis_and_reports_errors(self):
        result = collector.collect([SRC_A, SRC_B], fetcher=self.fetcher, now=NOW, retry_delay=0)
        self.assertEqual([i.title for i in result.items["ia"]], ["Novo modelo & benchmarks"])
        self.assertEqual(result.items["dev"], [])
        self.assertEqual(result.errors, [("B", "HTTP 404")])
        self.assertEqual(result.total, 1)

    def test_unexpected_errors_do_not_abort_collection(self):
        def broken(url):
            raise ValueError("boom")

        result = collector.collect([SRC_A], fetcher=broken, now=NOW)
        self.assertEqual(result.total, 0)
        self.assertEqual(result.errors, [("A", "erro inesperado: ValueError")])

    def test_to_json_shape(self):
        result = collector.collect([SRC_A], fetcher=self.fetcher, now=NOW)
        data = collector.to_json(result, NOW, 24)
        self.assertEqual(set(data["items"]), {"ia", "dados", "dev", "design", "carreira"})
        self.assertEqual(data["items"]["ia"][0]["published"], "2026-12-05T12:00:00+00:00")

    def test_check_sources_reports_each_feed(self):
        ok, bad = collector.check_sources([SRC_A, SRC_B], fetcher=self.fetcher, retry_delay=0)
        self.assertIsNone(ok.error)
        self.assertEqual((ok.entries, ok.dated), (3, 2))
        self.assertEqual(bad.error, "HTTP 404")


if __name__ == "__main__":
    unittest.main()
