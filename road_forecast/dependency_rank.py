"""Apply the reviewed-dependency term to the plans-and-text ranking."""

from datetime import date
from math import isfinite
import json
from pathlib import Path

from road_forecast.plan_text_model import sigmoid


DEFAULT_DEPENDENCY_FIT = Path(__file__).with_name("dependency-score-fit.json")
RANKING_METHOD = "plans_text_and_reviewed_dependencies"


def dependency_score(logit, coefficient, has_dependency):
    return sigmoid(logit + coefficient * bool(has_dependency))


def load_dependency_fit(path, day):
    fit = json.loads(path.read_bytes())
    if (fit["schema"] != 1 or fit["status"] != "experimental"
            or fit["feature"] != "reviewed_incoming_prerequisite"
            or date.fromisoformat(fit["training_cutoff"]) >= day
            or not isfinite(fit["coefficient"])
            or fit["labeled_targets"] < 3):
        raise ValueError("Dependency coefficient does not have eligible prior training")
    return fit


def dependency_queue(projects, fit, day):
    results = []
    for baseline_rank, row in enumerate(projects, 1):
        accepted = [edge for edge in row.get("dependency_edges", [])
                    if edge["day"] <= day.isoformat() and edge.get("source") and edge.get("quote")
                    and edge.get("url") and edge["source"] != row["id"]]
        logit = row["score_calculation"]["logit"]
        adjusted = dependency_score(logit, fit["coefficient"], accepted)
        results.append({"id": row["id"], "title": row["title"], "sector": row["sector"],
                        "baseline_rank": baseline_rank, "baseline_score": row["model_score"],
                        "score": adjusted, "edges": accepted,
                        "dependency_contribution": fit["coefficient"] if accepted else 0.0})
    ordered = sorted(results, key=lambda row: (-row["score"], row["id"]))
    return [{**row, "rank": index} for index, row in enumerate(ordered, 1)]


def rank_with_dependencies(projects, fit, day):
    """Publish the adjusted order while retaining the original score and rank."""
    by_id = {row["id"]: row for row in projects}
    if len(by_id) != len(projects):
        raise ValueError("Duplicate project in plans-and-text ranking")
    return [
        {**by_id[row["id"]], "rank_score": row["score"], "dependency_ranking": {
            "base_rank": row["baseline_rank"], "contribution": row["dependency_contribution"],
            "edges": row["edges"],
        }}
        for row in dependency_queue(projects, fit, day)
    ]
