# Michigan bid forecast horizons

Test whether graph message passing improves the discovery of dated Michigan public bid advertisements at 180, 365 and 730 days. Fit each horizon separately before evaluating the same forecast weeks at all three horizons.

## Frozen comparison

- Reuse the Michigan combined-study archive, exact JobNet or reviewed scope joins, dated plan and text features, and three edge types. The primary lane admits independently dated inputs. A second lane includes reconstructed records as a sensitivity check.
- The outcome is the earliest verified advertisement retained for the exact scope. Later rebids and closing-date proxies stay out of labels under the original inventory rules. Use archive follow-up through June 30, 2026.
- Use a five-project Monday queue. Score forecasts in 2021 through June 2024, including only weeks with complete 730-day calendar follow-up and valid fits at all three horizons. Refit once per calendar year using information through the preceding December 31. Use first-of-month snapshots for training.
- The training horizon must end by the fit cutoff. A verified advertisement must also have occurred by that cutoff. Label a verified ad in days 1 through the horizon as positive. A later verified ad available by the cutoff is a known-late training example. Unverified outcomes and already-posted scopes provide no training label. Mature calendar follow-up does not establish complete archive coverage.
- Compare the existing plans-and-text logistic model, the existing neural architecture with messages disabled, and the same neural architecture with typed messages enabled. Both neural arms receive the same relationship summaries. Use 12 epochs and fixed seeds 41 and 42. Enable a relation only if the training fold has at least one labeled target for that relation. With no supported relations, reuse the matched flat scores. Use stable project ID tie-breaking and keep the same slots and candidates in all arms.
- Primary results are distinct retained advertisements found and first-alert lead time. Compare GNN with plans and text and with the matched flat network. Report shared notices earlier, tied or later and count cases where the GNN selected an in-window notice via a candidate with an active incoming edge. Findings are descriptive given archive coverage and retrospective scope review.

Save input digests, fit receipts and the forecast queues before computing outcome metrics. Keep results local and separate from the live forecast.
