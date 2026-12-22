# Folio — AI Knowledge Inbox

[GitHub repository](https://github.com/PrabhavKarve/AI-Knowledge-Box)

Save notes and public web pages, ask questions across your library, and click a citation to read the passage behind an answer.

## Run locally

Install Git, Python 3.11 and Node.js 22. You need an OpenAI API key with access to the models below for indexing and answers.

**1. Clone and build** in Windows PowerShell. If you already have the project open, skip the first two commands.

```powershell
git clone https://github.com/PrabhavKarve/AI-Knowledge-Box.git
Set-Location AI-Knowledge-Box
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd install
npm.cmd run build
Set-Location ..
```

**2. Configure OpenAI.** Create or edit `.env` beside `requirements.txt`. Replace the placeholder with your key and keep the file private.

```dotenv
OPENAI_API_KEY=your_key_here
```

**3. Start the app** from the project root. FastAPI serves both the React interface and the API.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --no-access-log
```

Open [Folio](http://127.0.0.1:8000) or the [API docs](http://127.0.0.1:8000/docs). Press Ctrl+C to stop. For later runs, repeat step 3.

**Quick check.** Save a note saying “The launch is on Friday.” Once indexed, ask “When is the launch?” Open the citation to verify the answer. If indexing fails, the note stays saved. Select **Retry indexing** after resolving the error.

## Design decisions and tradeoffs

- **Local storage.** A single FastAPI process keeps items in Python dictionaries and searches a FAISS index in memory. JSON and FAISS snapshots in `data/` survive restarts without a database. Each save rewrites the library, so use one worker and keep collections small.
- **Hybrid search.** Overlapping passages preserve context. Keyword matching helps find exact terms, while cosine similarity finds related ideas. Limiting results keeps prompts short but can omit details from broad summaries.
- **Privacy.** OpenAI receives passages for indexing and the question with selected passages for answers. Each question is independent. Local files are unencrypted.

## Important parameters

| Setting | Default or limit |
|---|---|
| Embedding model and batch size | `text-embedding-3-small`, 64 passages |
| Answer model (`CHAT_MODEL`) | `gpt-4.1-mini` |
| Passage size and overlap | 1,000 characters, up to 150 shared |
| Ranking | 68% cosine similarity, 32% keyword coverage |
| Retrieval | Top 5 passages scoring at least 0.30 |

See the [assignment report](Assignment_Report.md#important-parameters) for input limits, timeouts and optional settings.
