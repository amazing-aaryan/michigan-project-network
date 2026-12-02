"""Read provisional non-road bid windows from specific public buyer plans."""

from datetime import date, datetime
import re

from road_forecast.alternate_notices import html, pdf, text_at
from road_forecast.public_pipeline_sources import clean, range_of_months, record, source
from road_forecast.sources import Capture, SourceError


GARFIELD_PLAN = "https://www.garfieldmi.gov/download/82377/tb-packet-5-26.pdf"
GARFIELD_MINUTES = "https://www.garfieldmi.gov/download/84401/tb-minutes-5-26.pdf"
GARFIELD_NOTICES = "https://www.garfieldmi.gov/community-information/active-announcements/"
GR_PLAN = "https://www.grandrapidsmi.gov/media/4xlpl01f/draft-project-plan-amendment-april-2026.pdf"
GR_NOTICES = ("https://www.grandrapidsmi.gov/departments/engineering/partner-with-us/"
              "construction-project-opportunities-bidding/")
GR_FUNDING = ("https://www.michigan.gov/egle/-/media/Project/Websites/egle/Documents/Funding/"
              "State-Revolving-Fund/DWSRF/Program-Documents/2027/Final-FY27-DWSRF-Intended-Use-Plan.pdf"
              "?hash=DA224B87DEC45908E7F79B215E6CCBBF&rev=e01c50960faa4f5bb33ee9a77ff7b93b")
MID_PLAN = "https://midmich.edu/about/projects/2023-campus-master-plan"
MID_BUYING = "https://midmich.edu/info-for/employees/business-services/purchasing"
MONTH_YEAR = r"[A-Z][a-z]+ 20\d{2}"


def month(value):
    return datetime.strptime(value, "%B %Y").date()


def plan_window(first, last=None):
    first, last = month(first), month(last or first)
    return range_of_months(first, first.replace(day=15), last)


def garfield(folder, today, previous=()):
    edition = date(2026, 5, 26)
    if edition > today:
        raise SourceError("Garfield's planning record is dated after the check")
    capture = Capture(folder, hosts={"www.garfieldmi.gov"})
    pages, receipt = pdf(capture, GARFIELD_PLAN)
    timing = text_at(pages, receipt, "Garfield DWSRF project plan", rf"Bidding ({MONTH_YEAR})",
                     day=edition, required=("GFA JOB NO. 22280", "4.3 Schedule for Design & Construction"))
    pages, receipt = pdf(capture, GARFIELD_MINUTES)
    approval = text_at(pages, receipt, "Garfield Township Board minutes",
                       r"seconded to adopt Resolution 2026-15-T Drinking Water State Revolving Fund \(DWSRF\) Project Plan",
                       day=edition, required=("Nays: None",))
    target = timing["passage"].removeprefix("Bidding ")
    row = record("garfield-dwsrf-22280", "GFA 22280 · Resolution 2026-15-T",
                 "Garfield Township lead service line replacement", "Drinking water",
                 "Charter Township of Garfield", ["Grand Traverse"], plan_window(target),
                 f"The board adopted the project plan. Its tentative schedule puts bidding in {target}.",
                 [timing, approval], stage="Adopted plan · tentative bid timing")
    return edition.isoformat(), [row], {}


def grand_rapids(folder, today, previous=()):
    edition = date(2026, 4, 10)
    if edition > today:
        raise SourceError("Grand Rapids' planning record is dated after the check")
    capture = Capture(folder, hosts={"www.grandrapidsmi.gov"})
    pages, receipt = pdf(capture, GR_PLAN)
    timing = text_at(pages, receipt, "Grand Rapids draft DWSRF amendment",
                     rf"Bidding ({MONTH_YEAR}) ({MONTH_YEAR})", day=edition,
                     required=("Table 5 – 2 Project Schedule", "DRAFT",
                               "Intermediate Tank, Sherman Street Watermain, Godfrey Avenue Watermain"))
    target = re.fullmatch(rf"Bidding ({MONTH_YEAR}) ({MONTH_YEAR})", timing["passage"])[1]
    funding = {"label": "EGLE final FY2027 funding plan", "url": GR_FUNDING, "page": 24,
               "passage": "7937-01a · City of Grand Rapids · Total award $0."}
    row = record("grwater-dwsrf-fy2027", "FY2027 DWSRF amendment · Table 5-2",
                 "Grand Rapids water system · Intermediate Tank, Sherman Street and Godfrey Avenue",
                 "Drinking water", "City of Grand Rapids", ["Kent"], None,
                 f"The draft proposed bidding in {target}. The final state plan shows a $0 award. "
                 "Verify replacement funding and updated bid timing.",
                 [timing, funding], stage="Funding and timing unconfirmed")
    return edition.isoformat(), [row], {}


def mid_michigan(folder, today, previous=()):
    capture = Capture(folder, hosts={"midmich.edu", "www.midmich.edu"})
    page, receipt = html(capture, MID_PLAN)
    heading = page.find("h2", string=re.compile(r"^\s*Single Person Restrooms\s*$"))
    if not heading:
        raise SourceError("Could not identify the single-person restrooms project in the campus plan")
    section = []
    for block in heading.find_all_next(["h2", "h3", "p", "li"]):
        if block.name == "h2":
            break
        section.append(block.get_text(" "))
    text = clean(" ".join(section))
    dates = re.search(rf"Bidding/Approval ({MONTH_YEAR})\s*[-–]\s*({MONTH_YEAR})", text)
    if not dates or "Mt. Pleasant Campus Investment $100,000" not in text or month(dates[2]) < month(dates[1]):
        raise SourceError("Could not verify the Mt. Pleasant restrooms scope, estimate and bidding period")
    row = record("midcollege-mtp-single-person-restrooms", "Campus Master Plan · Mt. Pleasant",
                 "Mt. Pleasant campus single-person restrooms", "Education", "Mid Michigan College",
                 ["Isabella"], plan_window(*dates.groups()),
                 f"The campus master plan lists bidding and approval from {dates[1]} to {dates[2]}. "
                 "The window covers the combined phase.", [source(receipt, "Mid Michigan College campus plan", dates[0])],
                 estimate=100_000, stage="Campus plan · tentative bid timing")
    return today.isoformat(), [row], {}
