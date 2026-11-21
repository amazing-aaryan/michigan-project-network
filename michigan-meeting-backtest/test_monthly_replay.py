from datetime import date
from pathlib import Path

import fitz
from collect_minutes import write_json
from method import embeddings, month_rank, slates
from prepare import classify, minutes_signals
from replay import Ranker, as_tensor, covered_label


def test_excludes_local_award_but_reads_pre_bid_steps():
    assert classify("Resolution to Approve a Construction Contract with [vendor] for Hill Street") is None
    assert classify("Resolution to Authorize Acquisition of Easements for the Nixon Corridor Improvement Project") == "right_of_way"
    assert classify("Resolution to Approve Engineering Design Services for the State and Hill Streets Improvements Project") == "design"


def test_timely_signal_and_two_fiscal_calendars():
    note = {
        "id": "e:24-0102", "file_number": "24-0102", "date": "2024-05-09",
        "quote": "Resolution to Authorize Acquisition of Easements for the Nixon Corridor Improvement Project",
        "stage": "right_of_way", "motion_evidence": True,
    }
    early, late = slates({"notes": [note], "plans": []}, (date(2024, 4, 30), date(2024, 5, 31)))
    assert early == []
    assert late[0]["events"][0]["id"] == note["id"]
    assert month_rank({"year": 2025}, date(2024, 8, 31)) == 2.0
    assert month_rank({"fiscal_amounts": {"2025": 1}}, date(2024, 8, 31)) == 3.0
    tensors = as_tensor([embeddings(late[0], date(2024, 5, 31))])
    for graph in (False, True):
        assert Ranker(graph)(*tensors).shape == (1,)


def test_excludes_same_day_and_late_advertisements():
    origin = date(2024, 1, 1)
    assert not covered_label({"_ad": origin}, origin)
    assert covered_label({"_ad": date(2024, 6, 29)}, origin)
    assert not covered_label({"_ad": date(2024, 6, 30)}, origin)
    assert not covered_label({"_ad": None}, origin)


def test_item_scope_and_motion_preamble(tmp_path: Path):
    from hashlib import sha256

    raw_file = tmp_path / "minutes-1.pdf"
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50, 60), "\n".join((  # noqa: FLY002
            "DC-1 24-1001 Appointments - Nominations",
            "Other business",
            "Resolution to Approve a Design on a Street That Is Outside the Item",
            "DC-3 24-0595 Enactment No: R-24-125 Approved",
            "A motion was made by a council member.",
            "that the Resolution be approved.",
            "",
            "Resolution to Authorize Acquisition of Easements for the Nixon Corridor",
            "Improvement Project",
        )))
        pdf.save(raw_file)
    write_json(tmp_path / "index.json", {"minutes": [{
        "id": 1, "file": raw_file.name, "sha256": sha256(raw_file.read_bytes()).hexdigest(),
        "body": "City Council", "published_utc": "2024-05-09T14:00:00Z",
        "meeting": "2024-04-15", "url": "https://example.invalid/minutes.pdf",
    }]})
    signals = minutes_signals(tmp_path)
    assert [(note["file_number"], note["stage"]) for note in signals] == [("24-0595", "right_of_way")]
    assert signals[0]["quote"].endswith("Improvement Project")
