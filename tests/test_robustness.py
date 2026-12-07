import json
import smtplib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tech_report import costs, mailer, main
from tech_report.config import ConfigError, load_config
from test_main_skill import RoutingLLM, run_write

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = mailer.Settings(host="h", port=465, user="u", password="p", sender="u", to=("a@b.c",))


def message():
    return mailer.build_message(SETTINGS, "A", "texto")


class FlakyClient:
    """SMTP falso: falha com os erros dados nas primeiras chamadas e depois entrega."""

    calls = 0
    errors: list = []
    sent = 0

    def __init__(self, *a, **k):
        FlakyClient.calls += 1
        if FlakyClient.errors:
            raise FlakyClient.errors.pop(0)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, *a):
        pass

    def send_message(self, *a, **k):
        FlakyClient.sent += 1


def reset(errors):
    FlakyClient.calls, FlakyClient.sent, FlakyClient.errors = 0, 0, list(errors)


class MailRetryTest(unittest.TestCase):
    def test_retries_transient_failures_then_delivers(self):
        reset([ConnectionResetError("x"), smtplib.SMTPServerDisconnected("y")])
        sleeps = []
        mailer.send(message(), SETTINGS, smtp_ssl=FlakyClient, sleep=sleeps.append)
        self.assertEqual((FlakyClient.calls, FlakyClient.sent), (3, 1))
        self.assertEqual(sleeps, [5.0, 10.0])

    def test_gives_up_after_three_attempts(self):
        reset([OSError("a"), OSError("b"), OSError("c")])
        with self.assertRaises(mailer.MailError):
            mailer.send(message(), SETTINGS, smtp_ssl=FlakyClient, sleep=lambda s: None)
        self.assertEqual(FlakyClient.calls, 3)

    def test_temporary_server_reply_is_retried_but_permanent_is_not(self):
        reset([smtplib.SMTPResponseException(451, b"try later")])
        mailer.send(message(), SETTINGS, smtp_ssl=FlakyClient, sleep=lambda s: None)
        self.assertEqual(FlakyClient.sent, 1)
        reset([smtplib.SMTPResponseException(550, b"no")])
        with self.assertRaises(mailer.MailError):
            mailer.send(message(), SETTINGS, smtp_ssl=FlakyClient, sleep=lambda s: None)
        self.assertEqual(FlakyClient.calls, 1)

    def test_bad_login_is_never_retried(self):
        reset([smtplib.SMTPAuthenticationError(535, b"bad")])
        with self.assertRaises(mailer.MailError) as caught:
            mailer.send(message(), SETTINGS, smtp_ssl=FlakyClient, sleep=lambda s: None)
        self.assertIn("login recusado", str(caught.exception))
        self.assertEqual(FlakyClient.calls, 1)


class CostLogTest(unittest.TestCase):
    def test_record_accumulates_same_day_and_prunes_old(self):
        data = costs.record(costs.record(costs.empty(), "2026-12-07", 0.5), "2026-12-07", 0.25)
        self.assertEqual(data["days"]["2026-12-07"], {"brl": 0.75, "runs": 2})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.json"
            data = costs.record(data, "2026-01-01", 0.1)
            costs.save(path, data, "2026-12-07")
            self.assertEqual(list(json.loads(path.read_text())["days"]), ["2026-12-07"])  # 120 dias
            self.assertEqual(costs.load(path)["days"]["2026-12-07"]["brl"], 0.75)

    def test_load_survives_garbage(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.json"
            self.assertEqual(costs.load(path), costs.empty())
            path.write_text('{"days": {"hoje": {"brl": 1}, "2026-12-01": {"brl": "x"}, "2026-12-02": {"brl": 0.4}}}')
            self.assertEqual(list(costs.load(path)["days"]), ["2026-12-02"])

    def test_totals_and_projection(self):
        data = costs.empty()
        for day in ("2026-12-01", "2026-12-02", "2026-12-03"):
            data = costs.record(data, day, 0.6)
        data = costs.record(data, "2026-11-30", 5)
        self.assertEqual(costs.month_total(data, "2026-12-03"), 1.8)
        self.assertEqual(costs.projected_month(data, "2026-12-03"), 18.6)  # 0,6 por dia x 31

    def test_warnings(self):
        data = costs.record(costs.empty(), "2026-12-07", 1.2)
        found = costs.warnings(data, "2026-12-07", 1.0, 30.0)
        self.assertEqual(len(found), 2)  # dia acima de R$ 1 e projeção (1,2 x 31) acima de R$ 30
        self.assertIn("R$ 1.20", found[0])
        ok = costs.record(costs.empty(), "2026-12-07", 0.6)
        self.assertEqual(costs.warnings(ok, "2026-12-07", 1.0, 30.0), [])
        over = costs.record(costs.empty(), "2026-12-07", 31)
        self.assertIn("acima do teto", costs.warnings(over, "2026-12-07", 99.0, 30.0)[0])

    def test_config_limits(self):
        config = load_config(ROOT / "config.yaml")
        self.assertEqual((config.daily_alert_brl, config.monthly_cap_brl), (1.0, 30.0))
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "c.yaml"
            bad.write_text((ROOT / "config.yaml").read_text().replace("daily_alert_brl: 1.0", "daily_alert_brl: 0"))
            with self.assertRaises(ConfigError):
                load_config(bad)


class WriteCostTest(unittest.TestCase):
    def test_costs_flag_logs_and_alerts_when_over_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "costs.json"
            with mock.patch.object(main, "_send_alert") as alert:
                code, data, _, _ = run_write(folder, RoutingLLM(), extra=("--costs", str(path)))
                logged = json.loads(path.read_text())
            self.assertEqual(code, 0)
            self.assertEqual(sum(d["runs"] for d in logged["days"].values()), 1)
            self.assertFalse(alert.called)  # custo de teste é bem menor que R$ 1
            with mock.patch.object(main, "_send_alert") as alert:
                main._record_cost(load_config(ROOT / "config.yaml"), str(path), datetime.now(timezone.utc), 5.0)
            self.assertTrue(alert.called)
            self.assertIn("alerta de custo", alert.call_args.args[0])

    def test_cost_log_failure_never_breaks_the_run(self):
        config = load_config(ROOT / "config.yaml")
        main._record_cost(config, "/nonexistent-folder/costs.json", datetime.now(timezone.utc), 0.5)  # só avisa


class AlertTest(unittest.TestCase):
    def test_failed_steps_are_named(self):
        env = {"OUTCOME_COLLECT": "success", "OUTCOME_RANK": "failure", "OUTCOME_WRITE": "skipped"}
        self.assertEqual(main._failed_steps(env), ["ranking"])
        self.assertEqual(main._failed_steps({}), [])

    def test_alert_text_and_custom_message(self):
        with mock.patch.object(main, "_send_alert", return_value=1) as send, mock.patch.dict(
            "os.environ", {"OUTCOME_WRITE": "failure", "GITHUB_REPOSITORY": "u/r", "GITHUB_RUN_ID": "42"}
        ):
            self.assertEqual(main.main(["alert"]), 0)
            subject, text = send.call_args.args
            self.assertIn("falhou", subject)
            self.assertIn("escrita e envio", text)
            self.assertIn("/u/r/actions/runs/42", text)
            main.main(["alert", "--subject", "S", "--text", "T"])
            self.assertEqual(send.call_args.args, ("S", "T"))

    def test_alert_exit_code_when_nothing_delivers(self):
        with mock.patch.object(main, "_send_alert", return_value=0):
            self.assertEqual(main.main(["alert", "--text", "x"]), 1)


if __name__ == "__main__":
    unittest.main()
