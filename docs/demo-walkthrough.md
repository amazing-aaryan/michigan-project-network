# Michigan Project Network — five-minute Pursuit customer walkthrough

*Before recording · Start in Edge on the Michigan map with **All counties** selected. Record the Edge window with microphone on and camera off. Stay in the same tab. Read the regular text aloud and follow the italicized cues.*

## 0:00–0:36 · The question I set out to test

*0:00 · Start recording on the full Michigan map.*

Hey Brandon. For this take-home, I wanted to test a question for Pursuit. Can a seller use the work cities are already doing to see what might go to bid next and decide when to act? Imagine I handle business development for a parks contractor in West Michigan. On Monday morning, I have fifteen minutes to decide what to track and what to put in front of my estimator. I built Michigan Project Network to help make that decision from public records.

## 0:36–1:16 · Look where my crews can work

*0:36 · Select **Muskegon** in the county dropdown. Point to **Current projects**, then **Predicted projects**.*

I’d start with a county our crews can serve. The app tells me if anything’s already advertised and gives me a list of projects to watch. I look for work my team would actually bid on.

*0:55 · Under **Predicted projects**, click **Third Street Wharf waterfront park rebid**.*

Say this one fits. Before I send it to estimating, I want to know how far along it is.

## 1:16–2:02 · Decide what to do with the lead

*1:16 · Under **Project dependencies**, select the design node marked **Prerequisite**. Point to the arrow and the explanation.*

The construction bid depends on the design team preparing the bid documents. So I’d keep the project on my own watchlist and follow up when the revised scope is available. That gives me a specific thing to watch when I come back next week.

*1:43 · Point to **Open original source**. Keep the graph in view.*

If I’m briefing my estimator, I can send them the city’s update and tell them which documents we’re waiting for.

## 2:02–2:48 · Show where that answer comes from

*2:02 · Keep the dependency and its source passage on screen.*

I used AI to build links like this. I asked it to find earlier work that could lead to a bid, identify what depends on it, and bring back the public record that explains the connection. The app stores the relationship with its source.

*2:24 · Scroll below the Wharf timeline and click **How this was predicted**. Point to **Bid records checked** and **Expected bid advertisement**.*

When the Wharf forecast refreshes, code checks for the supporting wording and looks for a replacement notice. The expected window comes from the city’s published target. I can see where the timing came from before I put it on my calendar.

## 2:48–3:21 · Choose what to open first

*2:48 · Open **Show the score calculation** and point to the factor list.*

If I have dozens of projects to scan, the ranking gives me a starting point. The model weights things like the age of the record and the time to the expected bid.

*3:05 · Scroll to **How the graph feeds the forecast**. Keep **Current ranking** selected. Click **Enables** and point to the rank change.*

A documented prerequisite can move a project up. I use that score to order my review.

## 3:21–3:50 · What the first tests answered

*3:21 · Click **Backtest results**. Point to the 634-package replay, then the **730 days** row.*

These tests started with projects I already knew about. The random walk inspired by the IBM paper changed none of the picks. In the two-year test, the neural model found twelve bids with the graph on and twelve with it off. With more time, I’d ask whether the graph could surface follow-on work before it has its own listing.

## 3:50–4:42 · Generate a candidate, then check it

*3:50 · Click **Current ranking**. Point to the arrow from design to construction.*

I’d look at how projects have progressed in the past. When a city funds design, what kinds of construction bids tend to follow, and how long do they take? I’d use those patterns and dated project links to propose possible follow-on work. Each candidate would name a buyer, an expected scope, a bid window, and the records behind it.

*4:17 · Hold on the graph while explaining how you’d score the predictions.*

I’d lock in the predictions before the bids come out. Then I’d measure how many matched an actual notice on buyer and scope, how far off the dates were, and how much warning the rep got. I’d compare that with a plans-only shortlist at the same review budget.

## 4:42–5:00 · What I’d bring to Pursuit

*4:42 · Press **Ctrl+Home** and click **Live forecast**. Hold on the list.*

That’s how I’d work at Pursuit. Build something a seller can try, then use real bid outcomes to decide what earns a place in their workflow.

*5:00 · Stop recording.*

## Evidence for the recording

The mapping was AI-assisted during the build. The Wharf refresh uses source checks in code and publishes the forecast and its evidence. The two backtests use separate historical cohorts. The 634-package replay tests a relationship walk. The two-year replay compares a graph neural network with the matched model and keeps five review slots per week. Scores in the live list are uncalibrated. The saved milestone and change notification are proposed Pursuit features. The prototype supports browsing, filtering, and opening evidence.

- [City update on the bid cancellation, design work, and April target](https://engage.zencity.io/muskegon-mi/en-US/projects/new-park/updates/medc-grant-extended-for-waterfront-park)
- [IBM Research paper on legislative prediction](https://www.ee.columbia.edu/~jwang/papers/SDM12_hgraph.pdf)
- [634-package first-listing replay](../research/michigan-plan-first-forecast-2026-11-30/README.md)
- [Two-year replay and Beaverton result](../research/michigan-gnn-horizons-2026-11-30/RESULTS.md)

## Live shortcuts

- [Michigan map](https://michigan-project-network-production.up.railway.app/) · [Wharf graph](https://michigan-project-network-production.up.railway.app/?county=26121&project=muskegon-third-street-wharf-rebid) · [Wharf evidence and score](https://michigan-project-network-production.up.railway.app/logic/?forecast=muskegon-third-street-wharf-rebid&county=26121&view=ranked#prediction) · [Prediction graph](https://michigan-project-network-production.up.railway.app/logic/?forecast=muskegon-third-street-wharf-rebid&county=26121&view=ranked#prediction-graph)
- [All upcoming projects](https://michigan-project-network-production.up.railway.app/forecast/#schedule-heading) · [All ranks and scores](https://michigan-project-network-production.up.railway.app/forecast/?view=ranked#schedule-heading)
- [2028–29 outlook](https://michigan-project-network-production.up.railway.app/outlook/) · [Ann Arbor dependency](https://michigan-project-network-production.up.railway.app/?county=26161&project=reviewed-housing-complex)
