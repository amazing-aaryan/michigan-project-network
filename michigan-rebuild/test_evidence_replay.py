"""Regression examples for source clocks, RSS URLs and directed as-of edges."""

from datetime import date

from evidence_replay import active_graph, admit_press
from press_sources import article, parse_feed


def test_modified_only_article_version_cannot_be_admitted_early():
    parsed = article(b"""
        <article><script type="application/ld+json">{"dateModified":"2025-06-01"}</script>
        <p>The city proposed replacing the bridge and roadway.</p></article>
    """)
    assert parsed["published"] is None
    assert parsed["public_by"] == "2025-06-01"
    url = "https://www.wemu.org/example"
    review = [{"id": "old", "url": url, "quote": parsed["passages"][0], "status": "signal",
               "kind": "independent_news", "published": "2022-11-30", "project": "Bridge replacement"}]
    captured = [{**parsed, "url": url, "sha256": "sha", "observed_at": "2026-11-21"}]
    admitted, decisions = admit_press(review, captured, "2024-12-31")
    assert not admitted
    assert decisions[0]["status"] == "later_version"
    admitted, _ = admit_press(review, captured, "2025-06-01")
    assert admitted[0]["public_by"] == "2025-06-01"


def test_feed_extracts_publisher_clock_and_rejects_external_links():
    items = list(parse_feed(b"""
      <rss><channel><item><title>Street repair</title>
      <link>https://www.wemu.org/example?utm_campaign=feed</link>
      <pubDate>Sat, 21 Nov 2026 05:00:00 +0000</pubDate></item>
      <item><link>https://outside.example/</link></item></channel></rss>
    """, "WEMU"))
    assert len(items) == 1
    assert items[0]["url"] == "https://www.wemu.org/example"
    assert items[0]["feed_published"] == "2026-11-21"


def test_graph_admits_direction_and_separate_nodes_only_by_cutoff():
    graph = {
        "projects": [{"id": "up", "title": "Upstream work"}, {"id": "down", "title": "Downstream work"}],
        "relationships": [{"from": "up", "to": "down", "kind": "enables", "source": {"date": "2026-02-01"}}],
    }
    projects = [{"id": "planned", "names": ["Downstream work"]}]
    assert active_graph(projects, graph, date(2026, 1, 31), str.lower) == (projects, [])
    nodes, edges = active_graph(projects, graph, date(2026, 2, 1), str.lower)
    assert nodes[1]["id"] == "edge:up"
    assert edges == [(1, 0, 0)]
