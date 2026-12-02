"""Regression checks for publication timing and as-of graph signals."""
import unittest

from replay import first_known, is_seed, label, ranking


class ForecastTests(unittest.TestCase):
    def test_first_known_filters_availability_before_issue(self):
        first = {"day": "2024-01-02", "available": "2025-01-03", "notice": "a"}
        second = {"day": "2024-01-03", "available": "2024-01-03", "notice": "b"}
        self.assertIs(first_known([first, second], "2025-01-03"), second)
        self.assertIs(first_known([first, second], "2025-01-04"), first)

    def test_future_window_definition_and_no_inferred_negative(self):
        row = {"origin": "2025-01-01", "buyer": "GLWA"}
        boundary = {"day": "2025-06-30", "notice": "x"}
        self.assertEqual(label(row, [boundary], [])["status"], "within_180")
        self.assertEqual(label(row, [{**boundary, "day": "2025-07-01"}], [])["status"], "recorded_late")
        self.assertEqual(label(row, [dict(boundary, day=row["origin"])], [])["status"], "already_advertised")
        self.assertEqual(label(row, [], [])["status"], "unknown")
        self.assertFalse(is_seed(row, boundary, "2025-06-30"))
        self.assertTrue(is_seed(row, boundary, "2025-07-01"))

    def test_walk_consumes_only_eligible_seed_and_preserves_baseline(self):
        common = {"family": "family-a", "groups": ["shared plant"], "plan_score": .65}
        rows = [
            {**common, "id": "seed", "title": "pump replacement"},
            {**common, "id": "sibling", "title": "pump upgrades"},
            {**common, "id": "neighbor", "family": "family-b", "title": "pump repairs"},
        ]
        sibling, neighbor = ranking(rows, [1, 2], [0])
        self.assertEqual(sibling["plan_text"], sibling["plan_text_walk"])
        self.assertEqual(sibling["eligible_seeds"], 0)
        self.assertGreater(neighbor["plan_text_walk"], neighbor["plan_text"])
        self.assertAlmostEqual(neighbor["plan_text_walk"] - neighbor["plan_text"],
                               .25 * neighbor["walk_relevance"])


if __name__ == "__main__":
    unittest.main()
