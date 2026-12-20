from django.test import SimpleTestCase

from .explanations import Explanation, explain


# Each scenario uses only opaque fact identifiers and synthetic state.
SCENARIOS = {
    "fresh": ("status", "market_time"),
    "stale": ("status", "market_time", "age"),
    "failed_retained": ("status", "snapshot", "latest_failure"),
    "provider_failure": ("status", "provider_code"),
    "rejected": ("status", "validation_code"),
    "late": ("status", "snapshot", "late_run"),
    "unknown_calendar": ("status", "calendar_unknown"),
    "unknown_source": ("status", "provenance_unknown"),
    "empty": (),
    "no_snapshot": ("status",),
    "partial": ("status", "missing_symbols"),
    "coverage": ("status", "coverage_code"),
    "time_regression": ("status", "market_time", "regression"),
    "rolled_window": ("status", "window"),
    "multi_symbol": ("status", "symbol_a", "symbol_b"),
    "database_failure": ("status", "rollback"),
    "running": ("status", "started"),
    "synthetic": ("status", "demo"),
    "revised": ("status", "revision"),
    "duplicate": ("status", "snapshot"),
}


class ExplanationTests(SimpleTestCase):
    def test_invalid_responses_always_use_original_facts(self):
        def timeout(_):
            raise TimeoutError

        def failure(_):
            raise RuntimeError("synthetic adapter failure")

        for name, facts in SCENARIOS.items():
            responses = [
                None, Explanation("wrong", facts), Explanation("status", ("unknown_id",)),
                Explanation("status", facts, abstain=True),
                Explanation("status", facts, language="other"),
                Explanation("status", (["unhashable"],)),
            ]
            for response in responses:
                with self.subTest(scenario=name, response=response):
                    self.assertEqual(explain(dict.fromkeys(facts), "status", lambda _: response), facts)
            for adapter in (None, timeout, failure):
                with self.subTest(scenario=name, adapter=adapter):
                    self.assertEqual(explain(dict.fromkeys(facts), "status", adapter), facts)

    def test_valid_reordering_keeps_exact_evidence(self):
        for name, facts in SCENARIOS.items():
            with self.subTest(scenario=name):
                self.assertEqual(
                    explain(dict.fromkeys(facts), "status",
                            lambda _: Explanation("status", tuple(reversed(facts)))),
                    tuple(reversed(facts)),
                )

    def test_adapter_receives_no_values_and_rejects_unbounded_identifiers(self):
        seen = []

        def adapter(dto):
            seen.append(dto)
            return Explanation("status", ("status",))

        self.assertEqual(explain({"status": "private synthetic text"}, "status", adapter), ("status",))
        self.assertEqual(seen, [{"schema_version": 1, "template_id": "status", "fact_ids": ("status",)}])
        self.assertEqual(explain({"unsafe/path": 1}, "status", adapter), ("unsafe/path",))
        self.assertEqual(len(seen), 1)
