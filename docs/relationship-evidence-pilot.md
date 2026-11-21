# Michigan project relationship evidence pilot

Source review completed November 20, 2026. Eleven official documents provided readable text in the pilot. Four records were scanned only on selected PDF pages. The retained corpus includes U-M Regents decisions and construction reports, Ann Arbor City Council records, the MDOT I-94 pilot FAQ, a SEMCOG amendment, and a WATS plan. Coverage is limited to those records and the named projects in the pilot registry.

## Verified relationships

| From → To | What the record establishes | Exact evidence |
| --- | --- | --- |
| **New Michigan Marching Band Practice Field → Wolverine Village** | Relocating the practice field freed the original site for the separately approved residential development. U-M later reported the move took place in 2024. | “To enable this project, we will also relocate the Marching Band practice field one block north” [December 8, 2022 Regents action, page 1](https://regents.umich.edu/files/meetings/12-22/2022-12-IX-21.pdf#page=1) · [Separate field construction authorization](https://regents.umich.edu/files/meetings/02-23/2023-02-IX-4.pdf#page=1) · [U-M account of the move](https://www.umichbonds.umich.edu/regents-of-the-university-of-michigan-mi/about/news/i6587?newsId=65354) |
| **Ruthven Building Renovation (P00012150) → Fleming Administration Building Demolition (P00019104)** | The renovation let central administration vacate Fleming. The Regents also cited the building’s condition. U-M later listed the demolition as substantially complete. | “With the relocation of the central administration offices and due to the significant structural and infrastructure needs in the building, we propose to demolish” [February 17, 2022 Regents approval, page 1](https://regents.umich.edu/files/meetings/02-22/2022-02-IX-12.pdf#page=1) · [Earlier sequencing decision, page 21](https://regents.umich.edu/files/meetings/02-17/2017-02-I-1.pdf#page=21) · [Completion report, page 1](https://regents.umich.edu/files/meetings/02-23/2023-02-II-2.pdf#page=1) · [U-M project IDs](https://umaec.umich.edu/projects/regents-action-items/?by=all) |
| **High-Level Trunkline Sewer Capacity Improvements, Part A → Central Campus Student Housing Complex** | The City identified relief sewer capacity needed to accommodate the housing complex’s projected wet-weather flows. Part B is municipal sewer rehabilitation. Approval covered the cost allocation, and the relationship describes the planned capacity requirement. | “to accommodate projected new flows from the University’s Student Housing Complex” [October 6, 2025 City Council record, Memorandum](https://a2gov.legistar.com/LegislationDetail.aspx?FullText=1&GUID=34500B3D-5406-4416-B02E-6E1A1CF8865E&ID=7681551&Options=&Search=) |

The export uses the dated planning or approval passage for each relationship. The historical completion corroboration for the first two cases is recorded separately above.

## What was tested

The nine pre-labeled cases include three supported directions and six controls. Controls include two jobs on the same highway, a step within one job, a street contract containing a housing service connection, a pilot intended to inform later investment, and two easy ways to misread the trunkline agreement. The central-campus housing cases share one development family. The holdback includes the Ruthven-to-Fleming case and four controls. This is a small, manually selected diagnostic. The implementation author had seen the source documents and case labels, and tests used known names rather than independently discovering the project inventory.

The historic graph rules emit zero directed links between distinct projects. The name-and-keyword retriever surfaced the exact supporting passage for all three positive cases and returned directional cue words in four of six controls. A keyword hit is a retrieval result.

| Model and output format | Correct direction out of 3 | Correct direction, type and stage out of 3 | Unsupported proposals out of 6 controls | Invalid outputs on scored cases |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 3B, from/to fields | 1 | 1 | 3 | 2 |
| Qwen2.5 7B, from/to fields | 0 | 0 | 1 | 0 |
| Qwen2.5 14B, from/to fields | 1 | 0 | 1 | 2 |
| Qwen2.5 14B, prerequisite field | 3 | 2 | 2 | 0 |

The first 3B run used JSON object mode without a field schema and recovered zero correct cases. The table uses schema-constrained runs. After the 7B model reversed an arrow while giving the right explanation, the next prompt asked the 14B model to name the prerequisite and derived the arrow in code. This was an exposed rerun on the same cases. The final variant retrieved the right direction for all three. It called Part A enabling work where the review specifies a capacity requirement, cited the relocation portion of the Ruthven evidence without the adjoining demolition language, and still proposed two unsupported edges. It misapplied the case for Part A to Part B and overread a sanitary service line item as enabling the whole 353 South Main project. Both controls stayed out of the reviewed export.

**Decision.** The original-source review and three-link export passed. The semantic reader remains a tool for finding candidates. The rebuilt graph displays the three verified links. Automated discovery still needs fresh project families and independently reviewed cases. The old road replay reproduced exactly. No text signal was introduced into the bid ranker.

## Reproduce the pilot

The collector uses Poppler and the same source capture and HTML parser as the existing Michigan document reader. It saves page text and verifies the stored publisher SHA-256. HTML evidence uses document sections and the exact passage. For scanned PDF pages, passing `--ocr` uses local Tesseract and Poppler. A reviewer must check any OCR citation visually. The pilot’s selected evidence pages had text layers.

```powershell
python -B -m road_forecast.relationships scan
python -B -m road_forecast.relationships infer --port 8765 --model MODEL_ALIAS
python -B -m road_forecast.relationships evaluate
python -B -m road_forecast.relationships export --out michigan-dependency-backtest/live-runs/relationship-evidence/relationship-export.json
python -B -m unittest discover -s michigan-dependency-backtest -p 'test*.py'
python -B verify_replay.py
```

Use the pinned alias served by the [local llama.cpp setup](document-reader.md). The scanner uses retained content by default. Passing `--refresh` fetches the publisher versions again. The export requires a source-review record and checks the version, location, quotation, and both endpoint identities. The [case and review file](../road_forecast/relationship-review.json) records the decisions. Inference results, including errors and abstentions, are kept in the local evidence store before any human decision. For later documents, copy the shape of an `expected` record into a local decision JSON, retain the source and identity digests, and record it with `python -B -m road_forecast.relationships review --decision PATH`. A later decision can supersede a review while preserving the earlier record.

The [text-first plan](../plans/text-first-michigan-project-network.md) calls for a broader, independent evaluation before treating the reader as dependable. Forecasting value remains a separate experiment with its own time split and first-advertisement endpoint.
