from datetime import date, datetime
from pathlib import Path
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

from road_forecast.alternate_notices import THREE_RIVERS_BIDS, east_grand_rapids_notice, three_rivers
from road_forecast.municipal_bid_tracking import EGR, THREE_RIVERS, compare_window, municipal_tracking, parse_abonmarche


def markup(raw):
    return BeautifulSoup(raw, "html.parser")


def receipt(url):
    return {"final_url": url, "sha256": "fixture", "observed_at": "2027-06-07T13:00:00Z"}


class MunicipalTrackingTests(unittest.TestCase):
    def test_undated_plan_room_observation_cannot_use_bid_opening_date(self):
        listing = """
        <article class="bid-project-block" id="projectStep3">
          <div class="project-details">
            <p class="project-owner">Project owner: City of East Grand Rapids</p>
            <h3 class="project-title">Waterfront Park Phase II Improvements</h3>
          </div>
          <p>Bid Opening Date March 3, 2027</p>
          <a href="/wp-content/uploads/ad.pdf">Bid Advertisement</a>
        </article>
        """
        fillers = ('<div class="project-details"><p class="project-owner">Another owner</p>'
                   '<h3 class="project-title">Another project</h3></div>') * 20
        url = "https://www.abonmarche.com/bids/"
        matches, observations, _ = parse_abonmarche(
            markup("<p>View Archived Bids</p>" + listing + fillers), receipt(url), date(2027, 1, 15))
        self.assertEqual(matches, [])
        self.assertIsNone(observations[0]["publication_date"])
        self.assertEqual(observations[0]["observed_by"], "2027-01-15")
        self.assertEqual(observations[0]["key"], "https://www.abonmarche.com/wp-content/uploads/ad.pdf")

    def test_east_grand_rapids_uses_publisher_date_instead_of_closing(self):
        title = "Waterfront Park Phase II Construction"
        url = "https://www.eastgrmi.gov/bids.aspx?bidID=42"
        bid = f"""<table>
        <tr><td><span class="BidDetail"><strong>Bid Title:</strong></span></td>
            <td><span class="BidDetailSpec">{title}</span></td></tr>
        <tr><td><span class="BidDetail"><strong>Category:</strong></span></td>
            <td><span class="BidDetailSpec">Construction Bids</span></td></tr>
        <tr><td><span class="BidListHeader">Publication Date/Time:</span></td></tr>
        <tr><td><span class="BidDetail">2/24/2027 12:00 AM</span></td></tr>
        <tr><td><span class="BidListHeader">Closing Date/Time:</span></td></tr>
        <tr><td><span class="BidDetail">3/24/2027 3:00 PM</span></td></tr>
        </table>"""
        with patch("road_forecast.alternate_notices.html", return_value=(markup(bid), receipt(url))):
            observation = east_grand_rapids_notice(None, url, title, date(2027, 3, 1))
        self.assertEqual(observation["publication_date"], "2027-02-24")
        rows = municipal_tracking({}, {EGR: {"observations": [observation]}}, {},
                                  datetime.fromisoformat("2027-03-01T09:00:00-05:00"))
        self.assertEqual(rows[0]["comparison"], "in window")

    def test_three_rivers_checks_exact_construction_scope_and_publication_metadata(self):
        title = "Bid Notice: Lead and Galvanized Service Line Replacement"
        url = "https://www.threeriversmi.org/2027/06/lead-construction/"
        archive = markup(f"""<article class="l-post"><h2 class="post-title"><a href="{url}">{title}</a></h2>
        <time class="post-date" datetime="2027-06-03T12:00:00-04:00"></time></article>
        <article class="l-post"><h2 class="post-title"><a href="/2026/04/street/">Street repairs</a></h2>
        <time class="post-date" datetime="2026-04-01T12:00:00-04:00"></time></article>""")
        public_page = markup(f"""<header class="the-post-header"><h1>{title}</h1>
        <span class="posted-on"><time datetime="2027-06-03T12:00:00-04:00">June 3</time></span></header>
        <a href="/uploads/ad.pdf">Advertisement for Bids (PDF)</a>""")
        ad = "Advertisement for Bids. City of Three Rivers. Lead Service Line Replacement. Project 876880."
        with patch("road_forecast.alternate_notices.html", side_effect=[
            (archive, receipt(THREE_RIVERS_BIDS)), (public_page, receipt(url)),
        ]), \
                patch("road_forecast.alternate_notices.pdf", return_value=([ad], receipt(url + "/ad.pdf"))):
            _, _, holds, checks, _ = three_rivers(Path("."), date(2027, 6, 7))
        rows = municipal_tracking({}, holds, {"Three Rivers": checks},
                                  datetime.fromisoformat("2027-06-07T09:00:00-04:00"))
        self.assertEqual(rows[1]["comparison"], "late")
        self.assertTrue(rows[1]["observations"][0]["advertisement"])

    def test_prior_observation_survives_outage_and_prevents_later_ad_substitution(self):
        undated = {"observed_by": "2027-01-15", "publication_date": None,
                   "source": {"url": "https://www.abonmarche.com/bids/"}}
        later = {"observed_by": "2027-02-01", "publication_date": "2027-02-01",
                 "source": {"url": "https://www.eastgrmi.gov/bids.aspx?bidID=42"}}
        first_issue = municipal_tracking({}, {EGR: {"observations": [undated]}}, {},
                                         datetime.fromisoformat("2027-01-15T09:00:00-05:00"))
        followup = municipal_tracking({"municipal_tracking": first_issue}, {EGR: {"observations": [later]}}, {},
                                      datetime.fromisoformat("2027-02-01T09:00:00-05:00"))
        self.assertEqual(followup[0]["first_observed_by"], "2027-01-15")
        self.assertEqual(followup[0]["state"], "advertised")
        self.assertIsNone(followup[0]["comparison"])
        self.assertEqual(followup[0]["original_window"], first_issue[0]["original_window"])

    def test_ads_before_issue_are_not_forward_predictions(self):
        window = {"earliest": "2027-01-01", "latest": "2027-02-28"}
        self.assertEqual(compare_window(window, "2026-11-21"), "predates forecast")
        self.assertEqual(compare_window(window, "2026-11-23"), "on forecast issue date")
        self.assertEqual(compare_window(window, "2026-12-20"), "early")
