# Folio | AI Knowledge Inbox

## Setup

Install Python 3.11 and Node.js 22. Open PowerShell in the project folder and run these commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd install
npm.cmd run build
Set-Location ..
if (!(Test-Path .env)) { Set-Content -Path .env -Value "OPENAI_API_KEY=" -Encoding ascii }
```

Set `OPENAI_API_KEY` in `.env`. Keep the key private. Start the app with this command each time.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --no-access-log
```

Open [Folio](http://127.0.0.1:8000) in your browser.

## What the app does

Folio lets one person save notes and public web pages, then ask questions about them. Each answer includes clickable sources so the reader can check the original passages.

## How it works

The React interface sends notes and links to a FastAPI server. Trafilatura extracts text from web pages. The server splits the text into overlapping passages and sends them to OpenAI for indexing. Folio combines keyword matches with FAISS similarity search to find passages for OpenAI to use in its answer.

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

## Storage and limits

Folio saves content locally before indexing. If indexing fails, the note stays saved and you can select **Retry indexing**. Saved items survive restarts. Chat history clears on refresh. The library loads into memory, so this design suits small collections.
