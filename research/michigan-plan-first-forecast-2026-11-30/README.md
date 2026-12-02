# Michigan procurement from first recorded plan to advertisement

This first plan-based replay froze **634 packages** from GLWA pipeline editions and MDOT annual plan locks. Each package received one forecast at its first retained dated listing. The outcome was a documented, scope-matched solicitation advertised on days 1–180. The utility and highway results are separate. The test measures the discovery of documented notices rather than the probability that a project ever goes to bid.

## Outcomes in the frozen cohort

| Buyer | Packages | Documented within 180 days | Earliest documented ad after 180 days | Earlier or same-day ad | Unknown or ambiguous |
| --- | ---: | ---: | ---: | ---: | ---: |
| Great Lakes Water Authority | 74 | 18 | 13 | 0 | 43 |
| Michigan Department of Transportation | 560 | 128 | 244 | 26 | 162 |

The 128 MDOT package hits correspond to 104 distinct highway notices. Multiple JobNet projects can share a notice. GLWA's 18 hits contain eight explicitly typed RFPs, nine RFBs and one notice without a verified type. The 13 late GLWA occurrences and 244 late MDOT occurrences establish observed timing. An earlier unretained advertisement could change a late classification. Missing exact matches remain unresolved even after 180 days. [GLWA vendor archive](https://www.glwater.org/vendors/) · [MDOT bid-letting archive](https://www.michigan.gov/mdot/business/contractors/bid-letting)

## Equal-budget ranking

Each issue had five slots, or fewer if the first-listing cohort was smaller. The table counts distinct verified in-window notices found.

| Method | GLWA, 27 reviews | MDOT, 30 reviews |
| --- | ---: | ---: |
| Published timing | 8 | 8 |
| Published timing and title similarity | 8 | 9 |
| Timing, title similarity and relationship walk | 8 | 9 |

Each GLWA rule found two explicitly typed RFPs. The walk never changed which packages made the queue. It changed the order once on MDOT's December 2022 issue. The walk assigned nonzero relevance to 12 MDOT packages and one GLWA package. The sole GLWA issue with a graph signal had five packages for five slots, so it could not test whether the walk improves selection. These results do not establish an advantage from relationship evidence or calibrated probabilities. [Per-issue queues and outcomes](results.json)

The walk uses shared named facilities for GLWA and shared signed routes within a named county for MDOT. These are associations derived from public plan text. They do not stand in for prerequisites or for the voter graph in the original paper. The comparison tests whether following these associations to mature, previously verified in-window notices helps beyond local timing and text. The model uses no late or unresolved labels as training negatives. [Protocol](PROTOCOL.md) · [Random-walk paper](https://www.ee.columbia.edu/~jwang/papers/SDM12_hgraph.pdf)

## New follow-up evidence

- **Ash hauling.** The September 18, 2025 plan lists ash hauling. The GLWA cover gives October 31, 2025 as the advertisement date, 43 days later. Euna lists both the original and its rebid as cancelled. This package is a positive for publication and has separate cancellation evidence. [GLWA cover reproduced by GovTribe](https://govtribe.com/file/government-file/6-req-0005832-dot-fsa-pro-tpl-0003-solicitation-cover-instructions-to-vendors-dot-pdf) · [GLWA past opportunities](https://glwater.bonfirehub.com/portal/?tab=pastOpportunities)
- **7-Mile Sewer.** The September 27, 2024 plan lists rehabilitation. GLWA's cover for that scope gives November 5, 2026, 769 days later. The downloaded document matches the SHA-256 in its mirror URL. [2024 plan, page 53](https://www.glwater.org/wp-content/uploads/2024/09/GLWA-Audit-Committee-Binder-9.27.2024.pdf#page=53) · [GLWA solicitation cover](https://bqohpheioaljycjpwbjd.supabase.co/storage/v1/object/public/documents/documents/unique/81c72ae5214ccfb8da603cb9521974508ef8c484c7062b9351c37d3a3d0d3bec)
- **Cancellations and rebids.** The Euna scan confirmed five cancelled solicitation records across four plan packages. The biosolids rebid also appears as closed, with a January 14, 2026 advertisement in a reproduced cover. The original advertisement date is unresolved, so the package keeps its unknown timing status. Euna's list returns scheduled close dates but provides neither opening nor cancellation dates for these records. [Portal status extract](portal-status.json) · [Biosolids rebid cover reproduced by GovTribe](https://govtribe.com/file/government-file/1-req-0006445-a-dot-solicitation-cover-instructions-to-vendors-dot-pdf)
- **Other date checks.** The scoring ledger adds verified cover text for flooring, complaint software and WRRF pump drives. The complaint cover reproduction supplies the weekday and month/day, with the year resolved from its dated 2026 deadlines and the mirror posting date. Four cover dates rely on mirror text copies of original GLWA documents without verified original bytes. The exact-execution lane excludes the documented Meldrum successor because it expanded the noted VR-15 scope to VR-15/VR-16. [Five added dated matches and source notes](glwa-supplement.json)

## Data and reproduction

GLWA starts with 77 normalized IDs across 157 entries in six editions. The replay merges three title aliases across two packages where the same CIP and scope are visible in successive plans. The Inkster Road advertisement therefore links back to the 2024 plan appearance, moving it outside the 180-day window. MDOT starts with verified annual locks and groups by exact JobNet ID. Reconstructed, outcome-selected rows stay outside the freeze. The two cohorts and all original page pointers are in the [candidate lock](candidate-lock.json). The inputs were previously examined in broader Michigan research. This is a retrospective diagnostic.

Each forecast sees only earlier confirmed in-window outcomes whose 180-day windows have ended. GLWA award attachment dates are conservative availability proxies. New cover findings enter the outcome audit at the current observation cutoff, so they never supply seeds to the 2024–2025 GLWA forecasts. Already-known ads are removed from the queues. The fixed comparators and outcome labels can be reproduced with Python, NumPy, SciPy and scikit-learn.

```powershell
python -B -m unittest discover -v
python -B replay.py
```

Run from this directory in a disposable checkout. The replay replaces candidate-lock.json and results.json in place. It writes the plan-only lock before matching outcomes. The outcome file retains input hashes, every rank score, each method's picks and the label evidence.
