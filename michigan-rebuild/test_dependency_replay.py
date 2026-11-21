from datetime import date

from dependency_replay import build_training, keep_relations, label, snapshot, trained_relations


def test_edge_and_label_cutoffs():
    projects = {
        "road": {
            "scope": "Road widening",
            "plans": [{"day": "2022-01-15"}],
            "signal": {"day": "2022-02-15"},
            "relation": 0,
            "outcome": {"day": "2022-05-01", "id": "bid-1"},
        }
    }
    jan = date(2022, 1, 31)
    feb = date(2022, 2, 28)
    may = date(2022, 5, 31)
    jan_rows, jan_batch = snapshot(projects, jan)
    feb_rows, feb_batch = snapshot(projects, feb)
    assert jan_rows[0]["signal"] is None
    assert jan_batch["edges"] == []
    assert feb_batch["edges"] == [(1, 0, 0)]
    assert label(feb_rows[0], feb, date(2022, 4, 30)) is None
    assert label(feb_rows[0], feb, may) == 1
    assert label(feb_rows[0], may, may) == 0
    assert snapshot(projects, may)[0] == []
    batches, contracts, edge_cases = build_training(
        {jan: (jan_rows, jan_batch), feb: (feb_rows, feb_batch)}, date(2022, 8, 31)
    )
    assert contracts == {"bid-1"}
    assert edge_cases == {"road"}
    assert [batch["labels"] for batch in batches] == [[1], [1, None]]
    assert trained_relations(batches) == {0}
    assert keep_relations([feb_batch], set())[0]["edges"] == []
    assert keep_relations([feb_batch], {0}) == [feb_batch]
