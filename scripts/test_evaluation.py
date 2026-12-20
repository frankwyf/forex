"""Offline unit tests for evaluation helpers."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.evaluate_local_explanations import SCENARIOS, prioritize
from scripts.evaluate_quality import load_rates


class EvaluationTests(TestCase):
    def test_priority_preserves_facts(self):
        for facts, expected in SCENARIOS.values():
            ordered = prioritize(facts)
            self.assertCountEqual(ordered, facts)
            self.assertEqual(ordered[0] if ordered else None, expected)

    def test_quality_rejects_incomplete_and_duplicate_input(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rates.csv"
            header = "date,base,quote,rate\n"
            rows = [f"2025-01-02,EUR,{quote},1\n" for quote in ("USD", "JPY", "GBP", "CHF")]
            path.write_text(header + "".join(rows), encoding="utf-8")
            self.assertEqual(len(load_rates(path)), 1)
            for invalid in (rows[:-1], rows + rows[:1]):
                path.write_text(header + "".join(invalid), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_rates(path)
