# Michigan bid ranking at 180, 365 and 730 days

The 730-day GNN found 12 distinct bid advertisements with independently dated evidence. The matched neural model found 12 with message passing disabled. The graph changed which opportunities made the queue and surfaced two municipal projects more than a year ahead that the flat model missed. It also missed two bids the flat model found. The experiment supports evaluating a two-year watchlist. It leaves the incremental value of message passing open.

## Independently dated evidence

Each arm got five project slots on each of the same 78 Mondays from January 2, 2023 through June 24, 2024. Counts deduplicate repeat selections and group projects covered by the same notice. The archive follow-up ended June 30, 2026.

| Horizon | Eligible verified ads | Plans and text | Same-input neural model | GNN | GNN vs. same-input model |
| --- | ---: | ---: | ---: | ---: | --- |
| 180 days | 53 | 8 | 5 | 5 | Same five at the same lead time |
| 365 days | 57 | 6 | 7 | 5 | Two missed. Five ties on shared ads. |
| 730 days | 67 | 8 | 12 | 12 | Two added and two missed. Ten ties on shared ads. |

At 730 days, seven of the GNN’s first alerts arrived more than a year ahead, compared with five for the same-input neural model and three for plans and text. All of the GNN’s shared strict-evidence alerts had the same lead time as the matched model. The seven longer-lead alerts reflect which ads entered the queue. The two GNN-only cases with an active municipal edge were:

| GNN-only bid at 730 days | First alert | Retained ad date | Lead time |
| --- | --- | --- | ---: |
| Ann Arbor–Ypsilanti fiber and conduit construction | Jan. 30, 2023 | Jan. 23, 2025 | 724 days |
| Beaverton Trail of Two Cities connector | Mar. 4, 2024 | Aug. 28, 2025 | 542 days |

The matched model alone surfaced two road ads, 18 and 102 days ahead. The GNN had a supported incoming edge on 54 of 4,018 project-week candidates, spanning two distinct projects. The strict folds supported municipal relationships. The archived prerequisite and same-job phase records supplied insufficient independently dated training links for these folds. Seeing an active edge identifies where the GNN could use it. This replay did not remove each edge from the fitted model and measure the resulting score change.

## Reconstructed evidence sensitivity check

| Horizon | Eligible verified ads | Plans and text | Same-input neural model | GNN |
| --- | ---: | ---: | ---: | ---: |
| 180 days | 65 | 7 | 3 | 6 |
| 365 days | 72 | 6 | 2 | 5 |
| 730 days | 81 | 3 | 5 | 11 |

At 730 days the GNN added seven ads and missed one against the matched flat arm. Four notices were shared. The GNN alerted earlier on one, at the same time on two, and later on one. The wider archive adds candidates and uses retrospectively reconstructed availability dates. Its scored folds supported municipal and same-job phase messages. Project-prerequisite message passing remains unevaluated in both lanes. The lanes have different candidate populations, so compare arms within each lane.

## How the replay worked

At each historical week, the rankers saw only the plan versions, text records and eligible graph links admitted by the previous day. We refit each horizon annually. A first-of-month training snapshot contributed a label only when its horizon had elapsed by the prior December 31 and a dated ad was already known by that cutoff. An ad inside the horizon was positive. A verified later ad was a known-late example. Unresolved projects contributed no label. The 730-day folds for 2021 and 2022 lacked known-late training examples, which limited the shared evaluation to 2023 and the first half of 2024.

The logistic baseline used local plans and text. Both neural models also received the same relationship summaries, used the same two seeds and trained for 12 epochs. The GNN additionally applied a learned update using messages from linked nodes. We saved each fold’s fit receipts and weekly selections before tallying hits. An independent recount reproduced the distinct notices and lead times from those queues. Separate boundary checks exercised horizon-specific labels, immature snapshots, unknown outcomes and input hashes.

The evidence supports ranking against the earliest verified notice retained for a matched scope. Archive coverage and exact joining limit the outcome inventory. Each horizon admits a different set of eligible ads. These results estimate neither statewide recall nor the probability that a current project will go to bid. The replay issued no new forecasts.

## Reproduce

Run from the repository root with Python, scikit-learn, CPU PyTorch, PyMuPDF, and Beautiful Soup. Supply a new output directory. The archived run manifest records the original workspace paths.

```powershell
python -B research/michigan-gnn-horizons-2026-11-30/replay.py research/michigan-gnn-horizons-2026-11-30/repeat
```

[Protocol](PROTOCOL.md) · [Input and fit configuration](run/manifest.json) · [Scored notices with source references and alert dates](run/results.json) · [Independently dated queues and fit receipts](run/independently_dated-queues.json) · [Reconstructed queues and fit receipts](run/reconstructed-queues.json)
