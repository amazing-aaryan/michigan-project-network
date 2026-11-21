# Text-first Michigan Project Network

This plan governs the relationship graph and county explorer. Build and evaluate a document reader first. The existing forecast blueprint remains the schedule-based baseline for a separate 365-day first-advertisement test.

## Evidence audit

- The historical replay consumed layout text from SEMCOG and WATS PDFs. It parsed project IDs, phase codes, fiscal years, scopes, counties and some costs. It matched bid records by ID and classified some scope text with patterns. The graph matched route names in those fields and grouped phases under the same job ID.
- The 2023–2025 replay counted 13 checked bid contracts in 30 review slots using the plan score, 13 with the same-job phase rule, and 12 with the prior-bid rule for a shared route and recorded county. The statewide-history reference got 9. These are results for the specific rules, regional candidate slate and checked-bid endpoint. Seventy-three of the 116 job-year outcomes remained unresolved. The November 20 audit rebuilt all three lock and score objects from the nine cached plan PDFs and layout transcripts plus the cached MDOT archive. All six matched the frozen objects.
- The graph did not read document narrative for an explicit relationship between distinct projects. Known row-boundary errors, route variants and partial archive coverage limit the existing work. Keep the frozen datasets and scores as baseline artifacts. Describe the phase and route rules by name in current-facing material.

[Architecture and parser limits](../docs/architecture.md) · [Phase replay](../michigan-dependency-backtest/RESULTS.md) · [Route replay](../michigan-dependency-backtest/cross-project/RESULTS.md)

## 1. Preserve and read the source text

- Start with the retained SEMCOG/WATS plans, amendment narratives and decision packets, MDOT project documents and notices, and the U-M project and procurement records already in scope. Register each document version with its publisher, public URL, source and capture dates, and hash. Inventory missing documents and pages.
- Extract page text and tables separately from PDFs. Retain page layout and row boundaries. Extract the main text, heading and row anchors from HTML. Use OCR on scanned pages and flag unreadable or uncertain spans. Keep original bytes beside the extracted passages so every quote can be verified.
- Produce dated project claims and proposed cross-project relationships. Each relationship identifies two distinct scoped projects, direction, relation type, and a verbatim supporting passage with page or section. Keep explicit prerequisites and enabling actions distinct from coordination, shared geography, and phases of a single job. Record whether the source describes a proposal, a requirement, or an action that actually occurred. Allow unknown identities, insufficient evidence and conflicting versions.
- Search by project IDs and names, then read the full paragraph or table context. Compare the current rule-based approach, a keyword passage baseline, and a meaning-based reader using the same corpus. Proposed graph edges enter a private review queue. Keep the existing forecast ranking independent of this pilot.

## 2. Verify extraction and measure what the reader adds

- Label a source-backed evaluation set with real supported links where available and difficult controls, including row bleed, reused names, shared routes, same-job phases, conditional or negated language, and superseded plans. Use separate development and held-out project families and document editions. Freeze the held-out judgments before tuning the reader. Keep synthetic test fixtures separate from measured publisher examples.
- Compare passage retrieval and relationship extraction over the same held-out records. Report counts and denominators for passage recall, correct project identity and direction, relationship precision and recall, and unresolved cases. Break out errors from missed documents, text extraction, project matching and interpretation. If the audit finds too few supported links to measure recall, report the evidence gap.
- A reviewer must verify each public dependency against the original source. Show the exact passage and date on the edge. If a source revision changes the passage or project identity, reopen review. Run at least one real document from original bytes through review and the public evidence export before presenting the graph as operational. Publish actual confirmed links where found and show review coverage where none are supported.

## 3. Build the explorer from reviewed evidence

- Keep the simple Michigan map, county picker, project lists and detail pages from the usability plan. Feed them reviewed project claims and relationship exports. Visually distinguish a dated source observation, a documented dependency, and a forecast. Show a source link and evidence date at the point of use. Keep the historical example accessible.
- Leave the 365-day schedule-based ranker as the comparison. Test text-derived signals in a separate, frozen time split against that ranker using the same candidate slate, first-advertisement endpoint and review budget. Enforce pre-cutoff document visibility, count bundles once, keep incomplete outcome histories unresolved, and report whether the text signals add anything. Display percentages only after separate calibration evidence.

[Initial source review and model diagnostic](../docs/relationship-evidence-pilot.md)
