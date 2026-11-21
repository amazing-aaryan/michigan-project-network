# Michigan public document reader

The reader turns text from public records into a dated review queue. It uses the publisher's original files and runs inference on a local llama.cpp server. The pilot manifest targets selected source passages across the 14 Michigan source groups. It does not establish archive completeness or measure extraction recall.

## Handoffs

1. **Capture.** Save publisher bytes and a receipt with the URL, retrieval time and SHA-256. Record failed fetches and the pages or excerpts selected. The capture run can be replayed offline.
2. **Extract.** Read each selected PDF page with `pdftotext -layout` or parse HTML text. Save that text before model inference. Give the model numbered source lines and ask for an event type, buyer, printed identifier, scope, explicit date and supporting line numbers. Scanned pages without a text layer and records that require client-side rendering need another acquisition route.
3. **Check citations.** Copy the evidence from the selected lines and check its boundaries against the full page or HTML line. Leave proposed fields blank when the quote does not support them. Keep identifier punctuation and reject clipped IDs. Preserve candidate records and rejected model output even when other requests fail. Completed blocks can be reused with the same document, model and schema.
4. **Resolve identity and meaning.** The handoff groups proposals only when the printed buyer, configured identifier namespace and complete ID agree. Funding identifiers, job IDs and bid IDs are different namespaces. A reviewer checks scope, event meaning and date against the publisher. Reviews attach to the exact evidence version and are append-only.
5. **Forecast.** A supported claim remains one input. The road forecast independently reconciles the effective plan, checks prior ads and requires evidence of coverage for the exact job. It then ranks eligible jobs using the programmed fiscal year. The document reader does not publish a forecast or apply a score change. Text-derived signals need a separate time-split evaluation before changing the ranking.

## Run

Use Python 3.10+, `pdftotext` and a local llama.cpp server. Pin the weights and serve them under the same model alias used by the client. Use a loopback address. No API credential is needed. The example uses a Windows executable and public Qwen weights. [llama.cpp server](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [Qwen weights](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/tree/7dabda4d13d513e3e842b20f0d435c732f172cbe)

```powershell
$model = 'Qwen2.5-3B-Instruct-Q4_K_M@626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d'
llama-server.exe -m path/to/qwen2.5-3b-instruct-q4_k_m.gguf --alias $model --host 127.0.0.1 --port 8765 -c 8192
```

From another shell, use the same model alias, capture the public sources, and pass the printed run ID to the reader. Exit code 2 means partial. The pilot's intentional page and excerpt limits count as partial.

```powershell
python -B -m road_forecast.documents capture --manifest road_forecast/document-pilot.json
python -B -m road_forecast.documents ingest --manifest road_forecast/document-pilot.json --from-run CAPTURE_ID --model $model
python -B -m road_forecast.documents review --id RECORD_ID --state supported --reason 'Checked the quoted event and exact scope against the source.'
```

The local directory `michigan-dependency-backtest/live-runs/document-evidence/` contains the original blobs, retained text, model results, run receipts, review decisions and `handoff.json`. Pending records and unlinked evidence remain available there for inspection. Original road refreshes write their extracted rows separately under `attempt-data/` even when the issue is withheld.

## November 20 pilot

The local Qwen reader processed 19 document selections across all 14 source groups and returned 23 distinct cited candidates. Review retained seven partial source claims and rejected sixteen records with incorrect roles, scope, identifiers, event labels, or dates. No complete package key or exact event date survived review. Examples of supported evidence include the two Saginaw street segments in the approved budget and the work scope in Sandusky's airport invitation.

The road backfill saved 1,171 plan rows and 872 advertisement records from existing capture receipts. The existing exact-ID road reconciliation reproduced eight prior-ad exclusions. Those deterministic records remain usable independently of the document reader. The optional Gemini road comparison on the weekly refresh still operates as a separate shadow method.
