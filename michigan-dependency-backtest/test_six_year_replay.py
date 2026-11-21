"""Regression checks for archived graph evidence and held-out queue accounting."""

from unittest import TestCase

from road_forecast.six_year_replay import graph_for, queue_stats


class SixYearReplayTests(TestCase):
    def test_route_graph_attributes_the_route_to_its_actual_document(self):
        phases = {"job": "12345", "scope": "US-23 and M-14", "source": "design",
                  "as_of": "2019-09-01", "page": 2}
        lock = {
            "cutoff": "2019-12-31",
            "plan_sources": [{"id": key, "url": f"https://example.gov/{key}.pdf", "sha256": value}
                             for key, value in [("construction", "a" * 64), ("design", "b" * 64)]],
            "forecasts": {"12345": {"construction": {"scope": "US-23 eastbound",
                                                    "source": "construction", "page": 8,
                                                    "as_of": "2019-07-31"},
                                     "edges": [{"from": phases}]}},
        }
        edges = {edge["target"]: edge["proof"] for edge in graph_for(lock)["links"]}
        self.assertEqual(edges["route:US-23"]["page"], 8)
        self.assertEqual(edges["route:M-14"]["page"], 2)
        self.assertEqual(edges["route:M-14"]["sha256"], "b" * 64)

    def test_checked_bundles_count_once_and_known_ads_get_no_lead(self):
        registered = {
            "plan_lock": {"cutoff": "2019-12-31", "review_slots": 3},
            "routes": {job: {"scores": {"plan": 0}} for job in ("1", "2", "3", "4")},
        }
        bid = {"contract": "bundle", "ad_day": "2020-01-10", "ad_url": "https://example.gov/n.pdf",
               "ad_page": 1, "ad_date_basis": "advertised"}
        hit = {"status": "new_checked_bid", "outcome": bid}
        audit = {"1": hit, "2": hit, "3": {"status": "known_ad"}, "4": {"status": "unresolved"}}
        result = queue_stats(registered, audit, "plan")
        self.assertEqual(list(result["hits"]), ["bundle"])
        self.assertEqual(result["median_printed_lead"], 10)
        self.assertEqual(result["known_ads_in_queue"], 1)
        bid["ad_day"] = "2019-12-31"
        with self.assertRaisesRegex(ValueError, "Prior notice"):
            queue_stats(registered, audit, "plan")
