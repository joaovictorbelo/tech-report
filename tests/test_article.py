import unittest

from tech_report import article

PAGE = """
<html><head><style>p {color: red}</style><script>var x = 'texto de script que não deve aparecer aqui';</script></head>
<body><nav><p>Menu de navegação com texto longo o bastante para passar do mínimo de caracteres.</p></nav>
<h1>Título curto</h1>
<p>Primeiro parágrafo do artigo, com texto suficiente para ser considerado conteúdo real.</p>
<p>curto</p>
<footer><p>Rodapé com texto longo o bastante para passar do mínimo de caracteres do filtro.</p></footer>
<p>Segundo parágrafo com <b>negrito</b> e &amp; entidades, também com tamanho suficiente.</p>
</body></html>
"""


class ExtractTextTest(unittest.TestCase):
    def test_keeps_article_paragraphs_and_drops_noise(self):
        text = article.extract_text(PAGE, 5000)
        self.assertIn("Título curto", text)
        self.assertIn("Primeiro parágrafo", text)
        self.assertIn("negrito e & entidades", text)
        for noise in ("Menu de navegação", "Rodapé", "script", "curto\n", "color: red"):
            self.assertNotIn(noise, text.replace("Título curto", ""))

    def test_truncates_at_word_boundary(self):
        text = article.extract_text(PAGE, 120)
        self.assertLessEqual(len(text), 121)
        self.assertTrue(text.endswith("…"))


class FetchArticlesTest(unittest.TestCase):
    def test_gone_is_none_and_errors_are_empty(self):
        def fake(url, max_chars):
            if url.endswith("gone"):
                raise article.ArticleGone("HTTP 404")
            if url.endswith("boom"):
                raise RuntimeError("falha inesperada")
            return f"texto de {url} ({max_chars})"

        result = article.fetch_articles(["https://x/ok", "https://x/gone", "https://x/boom"], 100, fetch=fake)
        self.assertEqual(result, ["texto de https://x/ok (100)", None, ""])

    def test_non_http_url_is_ignored(self):
        self.assertEqual(article.fetch_article("file:///etc/passwd"), "")


if __name__ == "__main__":
    unittest.main()
