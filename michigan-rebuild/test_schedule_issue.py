import json
from hashlib import sha256
from pathlib import Path

import pytest

from schedule_issue import build_issue, json_bytes


REVIEW = Path(__file__).with_name("reviewed") / "schedule-forecast.json"


def inputs():
    review = json.loads(REVIEW.read_bytes())
    notices = {
        "as_of": "2026-11-21T19:50:29+00:00",
        "notice_lettings": ["2026-11-20", "2026-12-04", "2026-12-11"],
        "advertisements": [],
    }
    history = [
        {"contract": f"55000-{i}", "ad_day": "2025-01-10", "day": "2025-02-07",
         "ad_date_basis": "advertised", "jobs": [str(i)]}
        for i in range(20)
    ]
    return review, notices, history


def test_windows_and_exact_job_holds():
    review, notices, history = inputs()
    notices["advertisements"] = [
        {"jobs": ["221601"], "ad_day": "2026-11-20"},
        {"jobs": ["227108"], "ad_day": None},
        {"jobs": ["208831"], "ad_day": "2026-12-20"},
    ]
    result = build_issue(review, notices, history)
    issue = result["issue"]
    assert {row["job"] for row in issue["withheld"]} == {"221601", "227108"}
    assert len(issue["projects"]) == 5
    lapeer = issue["projects"][0]
    assert lapeer["job"] == "208831"
    assert lapeer["window"]["central"] == "2026-12-25"
    assert result["pointer"]["id"] == issue["id"]
    assert sha256(json_bytes(issue)).hexdigest() == result["pointer"]["sha256"]


def test_old_notice_scan_cannot_publish():
    review, notices, history = inputs()
    notices["notice_lettings"] = ["2026-11-06"]
    with pytest.raises(ValueError, match="current official letting archive"):
        build_issue(review, notices, history)
