# Folio — AI Knowledge Inbox

A single-user FastAPI modular monolith serves a React interface and a JSON API. Save a note or public URL, ask a standalone question, then select a citation to read its source in the center panel.

## Run locally

Use Python 3.11 and Node 22. From the project root in PowerShell run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd install
npm.cmd run build
Set-Location ..
if (!(Test-Path .env)) { Set-Content -Path .env -Value "OPENAI_API_KEY=" -Encoding ascii }
```

Set OPENAI_API_KEY in .env. Keep this file private. Saving sends text to OpenAI for embeddings. Asking sends the question for embedding and the question plus retrieved passages for generation.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --no-access-log
```

Open http://127.0.0.1:8000 or visit /docs for interactive requests. Use one worker. Saved items and vectors survive restarts. Chat history stays in the browser until refresh. Rebuild after editing the frontend. Tests mock OpenAI and page extraction and require no key.

## Important parameters

| Parameter | Default or limit |
|---|---|
| `OPENAI_API_KEY` | Required for indexing and answers |
| `CHAT_MODEL` | `gpt-4.1-mini` |
| `WIKIPEDIA_CONTACT` | Optional public URL or contact email |
| Embedding model | `text-embedding-3-small` |
| Embedding batch size | Up to 64 passages per request |
| Passage size and overlap | 1,000 characters with up to 150 shared characters |
| Search score | 68% cosine similarity and 32% keyword coverage |
| Minimum score | 0.30 |
| Top K | Up to 5 qualifying passages per question |
| Title, note and question limits | 160, 50,000 and 1,000 characters respectively |
| Web page limits | 8 MB download, 15 seconds to fetch, 200,000 extracted characters |
| OpenAI requests | 35-second timeout and up to 1 retry |

Set the first three parameters in `.env` and restart the server after changes. The remaining values are defined in the backend code.

## Local storage

After each successful ingestion, the backend saves items.json, chunks.json and vectors.faiss in alternating data/0 and data/1 directories. The data/current.json manifest selects the committed version and records file checksums. Startup verifies the files and loads them into RAM without calling OpenAI. New questions still require an API key.

Use a single backend process. Saves are serialized and rewrite the complete library, which temporarily needs extra memory and up to two snapshots on disk. Searches continue against the last committed snapshot. Keep data/ private. Files are unencrypted and excluded from Git. Stop the server and copy the entire data/ folder for backup. Restore only trusted backups. If validation fails, startup stops to avoid overwriting damaged data.

## API

- POST /ingest accepts `{"type":"note","title":"Release","content":"Launch is Friday."}` or `{"type":"url","content":"https://example.org/article"}`. Returns the saved item with HTTP 201. The UI uses ?defer_index=true to display the item immediately and then calls POST /items/{id}/index. A zero chunk count means saved but unavailable for answers. Retry indexing from the item after a failure. Title is optional.
- GET /items returns newest first, including text, source URL when applicable, UTC timestamp and chunk count.
- POST /query accepts `{"question":"When is launch?"}`. Returns answer and sources with item ID, one-based chunk number, title, snippet and hybrid score. No supporting evidence yields an empty sources array.
- Errors use `{"error":{"code":"...","message":"..."}}`. JSON request logs record route, method, status and duration. Provider errors log the exception class.

## Design decisions

- backend/content.py fetches asynchronously, checks public destinations on each redirect and at DNS resolution, limits downloads to 8 MB and extracted articles to 200,000 characters and runs Trafilatura off the event loop. Plain text is decoded directly. JavaScript rendering and authenticated sites are outside scope. The stored source is the extracted text before chunking.
- backend/search.py recursively splits on paragraphs, lines, spaces and finally characters. A 1,000-character target keeps passages compact. Up to 150 characters of overlap preserve context across boundaries. Actual overlap depends on separators.
- backend/ai.py uses text-embedding-3-small. The dictionary, chunk list and FAISS IndexFlatIP are saved together in a worker thread after async embedding. Unit normalization makes inner product equal cosine similarity.
- Each question searches all chunks. Score = 0.68 × cosine + 0.32 × fraction of distinct non-stopword query terms matched. This favors meaning while rewarding exact identifiers. Keep up to five scores at least 0.30. These are initial heuristics to tune on labeled questions. Broad summaries can miss material outside the top five.
- One generation call uses structured output. Only retrieved IDs are accepted as citations. ID validation cannot verify factual entailment. The UI displays earlier turns locally and sends only the current question. Answers arrive together with citations.
- Exact scans, synchronous ranking and full library responses are suitable for small libraries. For growth, use incremental database writes, paginate summaries, move indexing to bounded workers, use an approximate index and inverted keyword index, and evaluate recall and citation quality. Before public deployment add authentication, per-user isolation, rate limits, request body limits and network-level egress controls.

For Wikipedia imports, set WIKIPEDIA_CONTACT in .env to a public project URL or contact email and restart the server. This contact is included in the User-Agent only for Wikipedia hosts.
