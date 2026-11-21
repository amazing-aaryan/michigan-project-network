# Gemini record processing

The refresh step reads the GitHub Actions repository secret GEMINI_API_KEY. The Python job sends batches of already public SEMCOG and WATS plan excerpts to Gemini 3.5 Flash-Lite. A response may identify an active or obligated design, right-of-way, or utility phase for the exact construction job. The runner checks the job, phase, fiscal year, and recorded status before resolving the selection to the original source excerpt. The observations do not establish that any phase is complete.

Run the same entry point locally with python -B forecast.py --refresh --gemini after supplying GEMINI_API_KEY to that process. The API key is used only in the HTTPS request header. Request bodies contain published job IDs, plan facts, and excerpts. Up to 10 uncached requests per refresh each cover up to 20 jobs. Retries reuse verified batch results from the private archive.

## Forecast comparison

The public issue retains the plan fiscal-year ranking. For each cutoff with complete source checks and a complete Gemini extraction, the private attempt archive contains the plan-only top 10 and the Gemini-assisted top 10. The experimental method adds one point for a job with a source-verified progress signal, which can only affect order within a fiscal year. Job IDs break remaining ties. Review both arms at the same cutoff, eligibility rules, and ten-slot budget against the first-advertisement outcomes after the window matures. A partial response or failed evidence check withholds the comparison. Neither rank is a probability.

The public status exposes processing counts and whether a comparison was archived. Supporting Gemini quotes and queue comparisons remain in the private refresh archive. The existing source-admission and ROAD_FORECAST_AUTOMATION gates still apply. Railway serves the export and requires no Gemini credential.
