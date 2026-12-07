import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tech_report import history, skills

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # segunda, 7h em Brasília
ROOT = Path(__file__).resolve().parent.parent


def sk(skill_id, area):
    return skills.Skill(skill_id, area, skill_id.upper(), "básico", "objetivo")


SKILLS = [sk("ia1", "ia"), sk("ia2", "ia"), sk("d1", "dados"), sk("dev1", "dev"), sk("c1", "carreira")]


def load_text(text):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.yaml"
        path.write_text(text, encoding="utf-8")
        return skills.load_skills(path)


class LoadSkillsTest(unittest.TestCase):
    def test_real_file_is_valid_and_covers_every_area(self):
        loaded = skills.load_skills(ROOT / "skills.yaml")
        self.assertGreaterEqual(len(loaded), 30)
        self.assertEqual({s.area for s in loaded}, {"ia", "dados", "dev", "design", "carreira"})

    def test_rejects_bad_entries(self):
        base = "skills:\n  - {id: a, area: ia, name: N, level: básico, goal: G}\n"
        self.assertEqual(len(load_text(base)), 1)
        bad = {
            "area": base.replace("area: ia", "area: sonhos"),
            "level": base.replace("básico", "mestre"),
            "dup": base + "  - {id: a, area: ia, name: N, level: básico, goal: G}\n",
            "goal": base.replace(", goal: G", ""),
            "link": base.replace("}\n", ", links: [{title: T, url: ftp://x}]}\n"),
            "empty": "skills: []\n",
        }
        for name, text in bad.items():
            with self.subTest(name), self.assertRaises(skills.SkillsError):
                load_text(text)


class PickTest(unittest.TestCase):
    def test_first_day_starts_with_first_area(self):
        self.assertEqual(skills.pick(SKILLS, [], "2026-12-07").id, "ia1")

    def test_rotates_areas_and_skips_seen(self):
        shown = [{"id": "ia1", "date": "2026-12-05"}]
        self.assertEqual(skills.pick(SKILLS, shown, "2026-12-07").id, "d1")
        shown.append({"id": "d1", "date": "2026-12-06"})
        self.assertEqual(skills.pick(SKILLS, shown, "2026-12-07").id, "dev1")

    def test_same_day_repeats_instead_of_advancing(self):
        shown = [{"id": "ia1", "date": "2026-12-06"}, {"id": "d1", "date": "2026-12-07"}]
        self.assertEqual(skills.pick(SKILLS, shown, "2026-12-07").id, "d1")

    def test_falls_through_to_next_area_when_one_is_exhausted(self):
        shown = [{"id": i, "date": "2026-12-0%d" % n} for n, i in enumerate(["d1", "dev1", "c1", "ia1", "ia2"], 1)]
        self.assertEqual(skills.pick(SKILLS + [sk("d2", "dados")], shown, "2026-12-09").id, "d2")

    def test_when_all_seen_picks_the_oldest(self):
        shown = [{"id": s.id, "date": f"2026-11-{n:02d}"} for n, s in enumerate(SKILLS, start=10)]
        shown[2]["date"] = "2026-10-01"  # d1 saiu há mais tempo
        self.assertEqual(skills.pick(SKILLS, shown, "2026-12-07").id, "d1")


class HistoryTest(unittest.TestCase):
    def test_missing_or_broken_file_is_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(history.load(Path(folder) / "nada.json"), history.empty())
            broken = Path(folder) / "b.json"
            broken.write_text("{não é json", encoding="utf-8")
            self.assertEqual(history.load(broken), history.empty())

    def test_today_uses_brasilia_date(self):
        self.assertEqual(history.today(datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc)), "2026-12-06")

    def test_record_replaces_same_day_and_normalizes_urls(self):
        data = history.record(history.empty(), NOW, ["https://a.example/x/?utm_source=z", "https://a.example/x"], "ia1")
        self.assertEqual(data["items"], [{"url": "https://a.example/x", "date": "2026-12-07"}])
        again = history.record(data, NOW, ["https://b.example/y"], "d1")
        self.assertEqual([e["url"] for e in again["items"]], ["https://b.example/y"])
        self.assertEqual(again["skills"], [{"id": "d1", "date": "2026-12-07"}])

    def test_seen_urls_ignores_today_and_old_entries(self):
        data = {"skills": [], "items": [
            {"url": "https://a.example/hoje", "date": "2026-12-07"},
            {"url": "https://a.example/ontem", "date": "2026-12-06"},
            {"url": "https://a.example/velho", "date": "2026-11-01"},
        ]}
        self.assertEqual(history.seen_urls(data, NOW), {"https://a.example/ontem"})

    def test_filter_candidates(self):
        cands = {"ia": [{"url": "https://a.example/ontem?utm_x=1"}, {"url": "https://a.example/novo"}], "dev": []}
        kept, removed = history.filter_candidates(cands, {"https://a.example/ontem"})
        self.assertEqual((removed, [i["url"] for i in kept["ia"]]), (1, ["https://a.example/novo"]))

    def test_save_prunes_old_items_and_roundtrips(self):
        data = {"version": 1, "skills": [{"id": "a", "date": "2026-01-01"}], "items": [
            {"url": "https://a.example/velho", "date": "2026-10-01"}, {"url": "https://a.example/novo", "date": "2026-12-06"}]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "h.json"
            history.save(path, data, NOW)
            loaded = history.load(path)
            self.assertEqual([e["url"] for e in loaded["items"]], ["https://a.example/novo"])
            self.assertEqual(loaded["skills"], data["skills"])  # habilidades nunca são podadas
            self.assertTrue(json.loads(path.read_text(encoding="utf-8"))["version"] == 1)


if __name__ == "__main__":
    unittest.main()


class AlreadySentTest(unittest.TestCase):
    def run_cmd(self, data, tmp):
        import argparse
        import os
        from tech_report import main as app

        path = Path(tmp) / "history.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        output = Path(tmp) / "out.txt"
        output.unlink(missing_ok=True)
        os.environ["GITHUB_OUTPUT"] = str(output)
        try:
            app.already_sent(argparse.Namespace(history=str(path)))
        finally:
            os.environ.pop("GITHUB_OUTPUT")
        return output.read_text(encoding="utf-8").strip()

    def test_detects_today_in_brasilia_time(self):
        import tempfile
        from datetime import datetime, timezone

        today = history.today(datetime.now(timezone.utc))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.run_cmd({"items": [{"url": "https://a/", "date": today}], "skills": []}, tmp), "sent=true")
            self.assertEqual(self.run_cmd({"items": [], "skills": [{"id": "x", "date": today}]}, tmp), "sent=true")
            self.assertEqual(self.run_cmd({"items": [{"url": "https://a/", "date": "2000-01-01"}], "skills": []}, tmp), "sent=false")
            self.assertEqual(self.run_cmd({"items": [], "skills": []}, tmp), "sent=false")
