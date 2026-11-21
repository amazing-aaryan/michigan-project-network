from datetime import date

from preplan_replay import (
    metrics, preplan, separate, snapshot, summarize, supervised, test_projects as prepare_cases,
)


def test_preplan_access_and_same_input_relation_evidence():
    cases = {
        "road": {
            "scope": "road reconstruction", "jobs": [],
            "signal": {"day": "2024-01-15"},
            "plan": {"day": "2024-04-01", "cost": 300},
            "edge": {"day": "2024-02-15", "relation": 0},
            "outcome": {"day": "2024-05-01", "id": "tender"},
        }
    }
    projects = prepare_cases(cases)
    jan = date(2024, 1, 31)
    feb = date(2024, 2, 29)
    assert preplan(cases["road"], jan)
    assert not preplan(cases["road"], date(2024, 4, 1))
    rows, before = snapshot(projects, jan)
    assert rows[0]["plan"] is None
    assert before["edges"] == []
    rows, after = snapshot(projects, feb)
    assert after["edges"] == [(1, 0, 0)]
    assert after["features"][0][-2:] == after["features"][1][-2:]
    assert after["features"][0][-2] == 1


def test_holdout_purges_the_complete_bid_family():
    projects = {key: {"outcome": None} for key in ("a", "b", "c", "other")}
    cases = {"road": {"jobs": ["a"], "outcome": None}}
    rows = [{"jobs": ["b", "c"], "contract": "bc"}, {"jobs": ["a", "b"], "contract": "ab"}]
    background, removed = separate(projects, cases, [], rows)
    assert list(background) == ["other"]
    assert removed == ["a", "b", "c"]


def test_metrics_require_an_observed_prospective_bid():
    cases = {
        "road": {
            "signal": {"day": "2024-01-15"},
            "plan": {"day": "2024-03-01"},
            "outcome": {"day": "2024-05-01"},
        },
        "unresolved": {
            "signal": {"day": "2024-01-15"},
            "plan": {"day": "2024-03-01"},
            "outcome": None,
        },
    }
    rankings = {"2024-01-31": {
        "active_heldout_edges": ["road"],
        "ranks": {"flat": {"road": 6, "unresolved": 3}, "graph": {"road": 5, "unresolved": 3}},
    }}
    result = metrics(summarize(cases, rankings))[180]
    assert result["graph_only"] == ["road"]
    assert result["positive_edge_cases_with_preplan_window"] == ["road"]
    assert result["verified_bid_cases_with_preplan_window"] == ["road"]


def test_funding_cuts_off_scoring_before_formal_construction_approval():
    case = {
        "signal": {"day": "2023-08-21"},
        "early_cutoff": {"day": "2024-03-01"},
        "plan": {"day": "2024-06-17"},
    }
    assert preplan(case, date(2024, 2, 29))
    assert not preplan(case, date(2024, 3, 1))


def test_opening_does_not_create_a_bid_advertisement_label():
    cases = {"road": {
        "signal": {"day": "2024-01-15"},
        "plan": {"day": "2024-03-01"},
        "outcome": None,
        "opening": {"day": "2024-05-01"},
    }}
    rankings = {"2024-01-31": {
        "active_heldout_edges": ["road"],
        "ranks": {"flat": {"road": 6}, "graph": {"road": 5}},
    }}
    assert not metrics(summarize(cases, rankings))[180]["graph_only"]
    assert metrics(summarize(cases, rankings, "opening"))[180]["graph_only"] == ["road"]


def test_training_waits_for_the_full_outcome_window():
    origin = date(2024, 1, 31)
    rows = [{"id": "a", "outcome": {"day": "2024-02-15", "id": "bid-a"}}]
    batches = {origin: (rows, {"features": [[1.0], [0.0]], "edges": [(1, 0, 0)]})}
    assert supervised(batches, date(2024, 7, 28)) == ([], set(), set())
    train, outcomes, edge_projects = supervised(batches, date(2024, 7, 29))
    assert train[0]["labels"] == [1, None]
    assert outcomes == {"bid-a"}
    assert edge_projects == {"a"}
