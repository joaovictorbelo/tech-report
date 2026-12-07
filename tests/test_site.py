import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tech_report import email_template, site
from tech_report.config import ConfigError, load_config

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parent.parent
PAGE_URL = "https://u.github.io/r/edicoes/2026-12-06.html"


def item(**over):
    base = {
        "title": "Modelo <novo> & rápido", "url": "https://a.example/p?x=1&y=2", "source": "Blog",
        "published": "2026-12-06T05:00:00+00:00", "what": "Fato um. Fato dois.", "why": "Importa.", "content": "TEXTO DO ARTIGO",
    }
    return {**base, **over}


SKILL = {"id": "s1", "area": "ia", "name": "Prompts", "level": "iniciante", "links": [{"title": "Guia", "url": "https://g.example/"}],
         "what": "O que é.", "why": "Por quê.", "steps": ["Passo A", "Passo B"], "check": "Pergunta?"}
WRITTEN = {"items": {"ia": [item()], "dados": [], "design": [item(title="Design", url="https://d.example/1")]},
           "skill": SKILL, "cost": {"total_brl": 0.6}, "warnings": ["aviso interno"]}


def edition_for(day: datetime, **over):
    return {**site.public_edition(WRITTEN, day), **over}


class PublicEditionTest(unittest.TestCase):
    def test_keeps_only_public_fields(self):
        edition = site.public_edition(WRITTEN, NOW)
        dumped = json.dumps(edition)
        self.assertNotIn("TEXTO DO ARTIGO", dumped)
        self.assertNotIn("cost", edition)
        self.assertNotIn("aviso interno", dumped)
        self.assertEqual(edition["date"], "2026-12-06")
        self.assertEqual(list(edition["items"]), ["ia", "design"])  # eixo vazio some

    def test_edition_date_uses_brasilia_time(self):
        late = datetime(2026, 12, 7, 1, 30, tzinfo=timezone.utc)  # 22h30 do dia 6 em Brasília
        self.assertEqual(site.edition_id(late), "2026-12-06")


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.page = site.render_edition(site.public_edition(WRITTEN, NOW), "")

    def test_structure_nav_and_skill(self):
        self.assertIn("Bom dia, domingo.", self.page)
        for target in ("#ia", "#design", "#habilidade"):
            self.assertIn(f'href="{target}"', self.page)
        self.assertNotIn('href="#dados"', self.page)
        self.assertIn("Prompts", self.page)
        self.assertIn("Passo A", self.page)
        self.assertIn('class="done-btn"', self.page)

    def test_escapes_text_and_urls(self):
        self.assertIn("Modelo &lt;novo&gt; &amp; rápido", self.page)
        self.assertIn('href="https://a.example/p?x=1&amp;y=2"', self.page)
        self.assertNotIn("<novo>", self.page)

    def test_unsafe_urls_become_inert(self):
        written = {"items": {"ia": [item(url="javascript:alert(1)")]}, "skill": None}
        page = site.render_edition(site.public_edition(written, NOW), "")
        self.assertNotIn("javascript:", page)

    def test_controls_present_and_no_secrets(self):
        self.assertIn("data-copy=", self.page)
        self.assertIn('class="rd"', self.page)
        self.assertIn('name="robots" content="noindex,nofollow"', self.page)
        self.assertNotIn("TELEGRAM", self.page)

    def test_empty_day(self):
        page = site.render_edition({"date": "2026-12-06", "items": {}, "skill": None}, "")
        self.assertIn("sem novidades", page)
        self.assertNotIn('class="nav"', page)

    def test_reading_minutes_never_zero(self):
        self.assertEqual(site.reading_minutes({"items": {}, "skill": None}), 1)
        long_text = " ".join(["palavra"] * 1000)
        self.assertEqual(site.reading_minutes({"items": {"ia": [{"title": "t", "what": long_text}]}, "skill": None}), 5)

    def test_save_button_and_snapshot_for_reading_later(self):
        self.assertIn('data-save', self.page)
        self.assertIn("Tenho interesse", self.page)
        self.assertIn('data-axis="ia"', self.page)
        self.assertIn('data-edition="2026-12-06"', self.page)
        self.assertIn('data-title="Modelo &lt;novo&gt; &amp; rápido"', self.page)
        self.assertIn('href="salvos.html"', self.page)  # link na abertura e no rodapé
        self.assertNotIn("TEXTO DO ARTIGO", self.page)

    def test_saved_page_is_a_static_shell(self):
        page = site.render_saved()
        for needle in ('data-page="saved"', 'id="saved-list"', 'id="export"', 'id="import"', "salvos.js", "Nada salvo ainda"):
            self.assertIn(needle, page)
        self.assertIn('<option value="design">Design</option>', page)
        self.assertNotIn('class="saved-link"', page)  # a própria página não aponta para si

    def test_prefix_for_nested_pages(self):
        page = site.render_edition(site.public_edition(WRITTEN, NOW), "../", "2026-12-05.html", None, "../arquivo.html")
        self.assertIn('href="../assets/site.css"', page)
        self.assertIn('href="2026-12-05.html" rel="prev"', page)
        self.assertIn('href="../arquivo.html"', page)


class BuildTest(unittest.TestCase):
    def test_builds_pages_index_and_archive_with_neighbours(self):
        with tempfile.TemporaryDirectory() as folder:
            for days_ago in (2, 1, 0):
                site.build_site(folder, edition_for(NOW - timedelta(days=days_ago)))
            root = Path(folder)
            self.assertEqual(sorted(p.name for p in (root / "edicoes").glob("*.html")),
                             ["2026-12-04.html", "2026-12-05.html", "2026-12-06.html"])
            middle = (root / "edicoes" / "2026-12-05.html").read_text(encoding="utf-8")
            self.assertIn('href="2026-12-04.html" rel="prev"', middle)
            self.assertIn('href="../index.html" rel="next"', middle)  # a mais recente vive na raiz
            index = (root / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="edicoes/2026-12-05.html" rel="prev"', index)
            self.assertNotIn('rel="next"', index)
            self.assertTrue((root / "salvos.html").exists())
            archive = (root / "arquivo.html").read_text(encoding="utf-8")
            self.assertIn('href="index.html"', archive)
            self.assertIn('href="edicoes/2026-12-05.html"', archive)
            self.assertLess(archive.index("index.html"), archive.index("2026-12-05"))  # mais recente primeiro

    def test_rebuild_without_edition_keeps_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            site.build_site(folder, edition_for(NOW))
            site.build_site(folder, None)
            self.assertTrue((Path(folder) / "edicoes" / "2026-12-06.html").exists())

    def test_old_editions_are_pruned(self):
        with tempfile.TemporaryDirectory() as folder:
            site.build_site(folder, edition_for(NOW - timedelta(days=40)))
            site.build_site(folder, edition_for(NOW - timedelta(days=10)))
            site.build_site(folder, edition_for(NOW), keep_days=30)
            names = sorted(p.stem for p in (Path(folder) / "data").glob("*.json"))
            self.assertEqual(names, ["2026-11-26", "2026-12-06"])
            self.assertFalse((Path(folder) / "edicoes" / "2026-10-27.html").exists())

    def test_ignores_stray_and_broken_data_files(self):
        with tempfile.TemporaryDirectory() as folder:
            site.build_site(folder, edition_for(NOW))
            data = Path(folder) / "data"
            (data / "2026-12-01.json").write_text("{quebrado", encoding="utf-8")
            (data / "notas.json").write_text("{}", encoding="utf-8")
            (data / "2026-12-02.json").write_text(json.dumps({"date": "2026-12-09", "items": {}}), encoding="utf-8")
            site.build_site(folder, None)
            self.assertEqual(sorted(p.name for p in (Path(folder) / "edicoes").glob("*.html")), ["2026-12-06.html"])

    def test_empty_archive_message(self):
        self.assertIn("Ainda não há edições", site.render_archive([]))

    def test_edition_url(self):
        self.assertEqual(site.edition_url("https://u.github.io/r/", "2026-12-06"), PAGE_URL)


class ShortEmailTest(unittest.TestCase):
    ITEMS = {"ia": [item()], "design": [item(title="Design", url="https://d.example/1", what="", why="")]}

    def test_short_email_has_button_one_sentence_and_whole_skill(self):
        r = email_template.render(self.ITEMS, NOW, 0.5, SKILL, PAGE_URL)
        self.assertIn("Ler a edição completa", r.html)
        self.assertIn(f'href="{PAGE_URL}#i-{site.item_id("https://a.example/p?x=1&y=2")}"', r.html)
        self.assertIn("Fato um.", r.html)
        self.assertNotIn("Fato dois", r.html)
        self.assertNotIn("Por que importa", r.html)
        self.assertIn("Passo A", r.html)  # habilidade inteira
        self.assertIn(PAGE_URL, r.text)
        self.assertIn("Passo A", r.text)
        self.assertNotIn("Fato dois", r.text)

    def test_without_page_url_email_is_the_full_edition(self):
        r = email_template.render(self.ITEMS, NOW, 0.5, SKILL)
        self.assertIn("Fato dois", r.html)
        self.assertNotIn("Ler a edição completa", r.html)

    def test_first_sentence(self):
        self.assertEqual(email_template.first_sentence("Um. Dois."), "Um.")
        self.assertEqual(email_template.first_sentence("versão 3.5 saiu hoje. Resto"), "versão 3.5 saiu hoje.")
        long = " ".join(["palavra"] * 60)
        out = email_template.first_sentence(long, 50)
        self.assertTrue(out.endswith("…") and len(out) <= 51)
        self.assertEqual(email_template.first_sentence(""), "")


class ConfigSiteTest(unittest.TestCase):
    def test_default_and_validation(self):
        config = load_config(ROOT / "config.yaml")
        self.assertTrue(config.site_url.startswith("https://") and config.site_url.endswith("/"))
        self.assertEqual(config.site_keep_days, 30)
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "c.yaml"
            bad.write_text((ROOT / "config.yaml").read_text(encoding="utf-8").replace("https://joaovictorbelo", "ftp://x"), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(bad)


if __name__ == "__main__":
    unittest.main()
