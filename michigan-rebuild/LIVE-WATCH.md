# Michigan live watch (as of 2026-11-21)

This is a dated, bounded watchlist based on MDOT's November 5, 2026 Twelve Month Projected Lettings Report (trunkline only), read through MDOT's web-indexed PDF rendition. A direct raw PDF fetch returned HTTP 403 during review. The report covers December 1, 2026 through November 30, 2027 and says the draft may change with program development. It lists route, location, work type, region, and letting date; it does not print native JobNet IDs. The report's letting date is not an advertisement date.

The [official program crosswalk](reviewed/schedule-crosswalk.json) subsequently resolved five JobNet IDs in a separate source. The two January 8 letting scopes still have unresolved IDs. The November 21 forecast issue combines this crosswalk with observed notice history and the historical ad-to-letting lag. It keeps the M-21 bridge timing under review because the program lists construction in FY2028–29.

## Remaining 2026

The local extracted advertisement snapshot has 872 captured records, including 569 with 2026 advertisement dates. Its latest ad date is November 13, 2026. As of November 21, those are observable pre-cutoff ad records, not evidence that all remaining projects are fully advertised. A concrete match is the December 4 Detroit I-94 package: the report lists I-94 from 2nd Avenue to Conner and bridge work at 14th Street and Brooklyn Street; the captured October 30 advertisement (page 2) prints jobs 223349, 224586, and 226319 and the matching limits. The December 11 I-94 Modernization Segment 3 ad is also present, but was not equated to a similarly named projected schedule row without exact limits. Do not infer remaining 2026 calendar-year work from a bid opening/letting date, and do not treat the MDOT projected schedule as proof of an ad issue date. The extraction is bounded and not a comprehensive statewide advertisement archive.

## 2027 scheduled candidates

`reviewed/live-watch.json` records seven geographically varied 2027 schedule rows and exact report page references, including two January 8 North Region projects. They are watch candidates, not predictions. Captured-ad matching is explicitly marked `not_matched_in_captured_ads`; this means no exact match was identified in the local captured extraction, not that no advertisement exists. The jobs arrays are empty because the schedule has no JobNet ID column and no exact independent crosswalk has been reviewed. For the January 8 letting, the historical 21–35 day ad-to-letting interval yields a conditional December 4–18, 2026 window. That is only a lag-based monitoring window, not a forecast of when MDOT will issue the ad. The adjacent M-21 bridge and roadway reconstruction are separate rows/scopes.

The next useful step is to resolve candidate IDs against MDOT's project/program records using route, termini, region, and work type, preserving reviewer confidence and row provenance. Only after that should the historical ad-to-letting lag be applied as a conditional timing range. Keep a later observed advertisement date separate from the projected letting date.

## Emerging local signals

The JSON keeps Ann Arbor's Washtenaw Avenue redesign and Pontiac Trail/Dhu Varren plan in an `emerging` list separate from the MDOT trunkline schedule. WEMU reported the Washtenaw concept with construction beginning in 2027, but its Stadium-to-South-University limits do not match the report's separate Rosedale-to-Oakwood pedestrian-improvements row. WEMU's June 2026 Pontiac Trail story describes planned local intersection, water-main, and accessibility work but gives no construction year; the farther-south roundabout is contingent on additional funding. Neither is merged into a scheduled MDOT candidate.

This watch is a representative sample, not a complete statewide inventory. The schema deliberately retains exact source locations, scope boundaries, archive limits, and uncertainty.
