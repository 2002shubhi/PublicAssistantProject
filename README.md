# Rajasthan Assistant Nerd

A source-backed proof of concept for discovering Rajasthan health and agriculture schemes. It performs deterministic **preliminary screening** and explains what is known, missing, or awaiting official verification.

This is not an official government service and does not make final eligibility decisions. Use synthetic profiles only. Do not enter Aadhaar/Jan Aadhaar numbers or upload personal documents.

## Current state

- Single-process Streamlit application—the recommended interface and deployment path
- Deterministic three-state rule engine:
  - `potentially_eligible`
  - `likely_ineligible`
  - `insufficient_information`
- 12 initial health/agriculture scheme candidates
- Field/source provenance and scheme versions
- Every initial record is deliberately `needs_review`; unclear rules return `insufficient_information`
- Optional FastAPI API and React reference implementation for future RAG/API experiments
- Backend test suite

## Architecture

```text
Streamlit guided questionnaire
            ↓
Versioned scheme JSON + official-source provenance
            ↓
Deterministic rule engine
            ↓
potential match | likely not a match | insufficient information
```

The future RAG layer may explain official text, retrieve application guidance, or ask questions. It should not independently make the eligibility decision.

## Run on Windows (PowerShell)

```powershell
cd PublicAssistantProject
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

Open `http://localhost:8501`. Tests: `$env:PYTHONPATH="backend"; .\.venv\Scripts\python.exe -m pytest -q backend/tests`.

## Keys and settings (optional)

The app works **without any key**: the "Check for me" tab is fully local, and the chat answers straight from the reviewed catalog (English and Hindi). Add a key only if you want the AI chat that understands free-form sentences and extracts your profile from them.

1. Copy `backend/.env.example` to a file named `.env` in the project root (it is ignored by git).
2. Open `.env` in a text editor and fill in `GEMINI_API_KEY=` (the default provider), or set `LLM_PROVIDER=anthropic` and fill `ANTHROPIC_API_KEY=`.
3. Restart the app. Never paste keys into chat or commit `.env`.

### Settings for a public site

| Variable | What it does | Default |
|---|---|---|
| `PUBLIC_URL` | Your site's address, so "Share this scheme" shows a full link | empty (relative link) |
| `REPORT_EMAIL` | Address behind the "Report wrong or outdated information" button | button hidden |
| `AI_CHAT_LIMIT_PER_SESSION` | AI answers one visitor can use before falling back to the catalog | 25 |
| `AI_CHAT_LIMIT_PER_DAY` | AI answers across all visitors per UTC day (resets on restart) | 500 |
| `WEB_SEARCH_LIMIT_PER_SESSION` | Live official-website searches (tier 2) per visitor | 5 |
| `WEB_SEARCH_LIMIT_PER_DAY` | Live searches across all visitors per UTC day | 100 |

**Tier 2 (live official-website search).** When the reviewed catalog has no answer and `GEMINI_API_KEY` is set, a button offers a search limited to `.gov.in` and `.nic.in` pages. Answers are always labelled unreviewed, never say whether you qualify, show how many statements an official page backs, and are withheld entirely if no official page backs them. The code is in `backend/app/web_tier.py`.

The site opens in Hindi. `?lang=en` opens English, and `?scheme=<id>&lang=hi` opens one scheme by itself, which is what the share link uses. Also set a spending cap on the Gemini key in Google's console, since the limits above reset when the app restarts.

## Voice

- **Speak a question / hear an answer (no key needed):** the Voice panel under the chat uses the browser's own speech features. Use **Chrome or Edge** on `http://localhost` or an `https://` address, allow the microphone when asked, speak, check the text that appears in the chat box, then press Enter. Speech recognition in Chrome/Edge uses the browser vendor's online service, so it needs internet.
- **Hindi:** recognition works in Chrome/Edge (language `hi-IN`). Reading answers aloud needs a Hindi voice on the device: on Windows go to *Settings > Time & language > Speech > Add voices* and add Hindi, or use Edge, which offers online Hindi voices.
- **Optional server speech (needs `GEMINI_API_KEY`):** when a Gemini key is set, the Voice panel also shows a recorder and a "Listen with Gemini voice" button that work in any browser, including Firefox.

## Crawler: draft new schemes from official pages

`backend/crawler/` reads official web pages and writes **draft** scheme records for a person to review. It never edits the live catalog by itself.

```powershell
$env:PYTHONPATH="backend"
.\.venv\Scripts\python.exe -X utf8 -m crawler.cli draft --url https://pmuy.gov.in/    # one or more official pages
.\.venv\Scripts\python.exe -X utf8 -m crawler.cli list                                # see drafts in data/candidates/
.\.venv\Scripts\python.exe -X utf8 -m crawler.cli promote <id> --reviewed-by "Your Name"
```

Safeguards: only `gov.in` and `nic.in` sites (change with `CRAWL_ALLOWED_DOMAINS`), `robots.txt` is obeyed, at most one request every 2 seconds per site, results are cached for 24 hours in `.crawl_cache/`, and a fact is kept only if the AI's quoted evidence appears word for word on the page. Drafts are always `needs_review`, carry no eligibility rules, and are marked as a possible duplicate when a similar scheme already exists. Pages that need JavaScript, and PDFs, are skipped with a message (PDF reading is not built yet).

## Keeping the site dependable

Run these from the project folder (first time: `.\.venv\Scripts\python.exe -m pip install -r requirements-crawler.txt`, then `$env:PYTHONPATH="backend"`).

| Task | Command | How often |
| --- | --- | --- |
| Collect official pages for the "Search official government websites" button | `.\.venv\Scripts\python.exe -m crawler.index --render` (takes about 15 minutes) | weekly |
| Check whether the pages behind each scheme changed or stopped loading | `.\.venv\Scripts\python.exe -m crawler.check_sources --render` | weekly |
| After re-reading a changed page and fixing the scheme | `.\.venv\Scripts\python.exe -m crawler.check_sources --accept <url>` | when flagged |
| Check and publish new scheme drafts (your computer only) | `.\.venv\Scripts\python.exe -m streamlit run review_app.py --server.port 8502 --server.address localhost` | as needed |

- The starting pages are listed in `data/sources/crawl_seeds.txt`. The collected text goes to `data/index/pages.jsonl`, which is not in git: run the indexer on whichever computer or server runs the site. Without it the button falls back to Google search through Gemini, which needs a key with search quota.
- Merit, selection and beneficiary lists are skipped because they name private people.
- Scanned PDFs are skipped by default. `--ocr` tries to read them with Gemini, but Gemini often refuses to copy government documents word for word.
- Scheme cards warn visitors when a source page has changed or has not been re-checked for 90 days (`STALE_AFTER_DAYS`).
- Common first questions are answered from memory for 6 hours (`AI_CACHE_HOURS`). Aadhaar, PAN, phone and account numbers and email addresses typed into the chat are masked before anything is stored or sent.
- Eligibility rules are only ever written and approved by a person.

## Schemes collected automatically

```powershell
$env:PYTHONPATH="backend"; .\.venv\Scripts\python.exe -m crawler.collect
```

Reads the official pages listed in `data/sources/detail_sources.json` and saves documents, steps, places, contacts and amounts to `data/collected/`. Each item must quote a line on the page, may not add numbers, and passes a second AI check. Hindi PDFs in the old Kruti Dev font are converted first. No person reviews the result, so the site labels it **From the official page** (or **Incomplete**), links each item to its source and never screens eligibility from it. `INCLUDE_COLLECTED=0` hides these records. Read the differences (`git diff data/collected`) after each run: the AI does not give identical results every time.

## Watch for new orders

```powershell
$env:PYTHONPATH="backend"; .\.venv\Scripts\python.exe -m crawler.watch_orders
```

Looks at the department pages in `data/sources/watch_pages.json` and lists documents that were not there last time, marking ones whose title suggests they affect a scheme we cover. Read each one, update the scheme if needed, then run it with `--done URL`. Run it weekly with `crawler.check_sources`; neither runs by itself. It only sees documents linked on those pages.

## Certificates, complaints, Hindi review, WhatsApp

- `data/sources/detail_sources.json` also covers Jan Aadhaar, caste, domicile and income certificates and Rajasthan Sampark complaints. `python -m crawler.collect --add --only ID` fills only a record's empty sections.
- `python -m crawler.hindi_review` writes `docs/hindi_review.csv` for a Hindi reader to correct.
- WhatsApp: see `docs/WHATSAPP.md`.

## Compare AI models

```powershell
.\.venv\Scripts\python.exe backend/evaluation/compare_models.py
```

Sends the same made-up questions, evidence and instructions to the website's Gemini model and to several OpenRouter models (`OPENROUTER_API_KEY` in `.env`). It saves a spreadsheet and a side-by-side page in `data/evaluation/model_runs/`. Use `--models` and `--questions` to change what is compared and `--max-cost` (default 1 US dollar) to limit spending. The automatic columns (citations, numbers not in the evidence, language) do not show whether an answer is correct: fill in the two score columns by hand.

## Run the Streamlit app

```bash
cd /prj/qct/webtech_hyd28/shubhi/RajasthanAssistantNerd
source backend/.venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Open `http://localhost:8501`.

The Streamlit path requires no Node.js, separate frontend server, CORS configuration, or API deployment.

## Run tests

```bash
cd /prj/qct/webtech_hyd28/shubhi/RajasthanAssistantNerd
source backend/.venv/bin/activate
PYTHONPATH=backend pytest -q backend/tests
```

## Project layout

```text
streamlit_app.py      Primary deployable interface
requirements.txt      Streamlit deployment dependencies
backend/app/          Shared models, repository, rules, services, optional API
backend/tests/        Rule and API tests
data/schemes/         Versioned scheme records
data/sources/         Source audit manifest
frontend/             Optional React reference UI
render.yaml           Optional FastAPI deployment configuration
```

## Scheme audit workflow

Before changing a record from `needs_review` to `verified`:

1. Open the responsible department's official page or document.
2. Verify that the scheme is active and applicable to Rajasthan.
3. Record exact eligibility conditions, exceptions, benefit details, and required documents.
4. Save page/section/quoted evidence in each source reference.
5. Encode only conditions explicitly supported by that evidence.
6. Add tests for passing, failing, and missing-information profiles.
7. Record source version/effective dates and review date.
8. Have a second reviewer check high-impact rules.

If a decisive condition remains unclear, retain it under `unresolved_conditions`; the system must return `insufficient_information`.

## Publish to your GitHub repository

Create a new **empty** GitHub repository named `RajasthanAssistantNerd`. The local repository is already initialized on branch `main`.

```bash
cd /prj/qct/webtech_hyd28/shubhi/RajasthanAssistantNerd
git add .gitignore .streamlit README.md requirements.txt streamlit_app.py backend frontend data render.yaml
git status
```

Review the staged files, then:

```bash
git commit -m "Build source-backed Rajasthan scheme screening POC"
git remote add origin https://github.com/YOUR_USERNAME/RajasthanAssistantNerd.git
git push -u origin main
```

Alternatively, after authenticating GitHub CLI:

```bash
gh auth login
gh repo create RajasthanAssistantNerd --public --source=. --remote=origin --push
```

Use only one remote-creation approach. No commit or push is performed automatically by this project.

## Deploy on Streamlit Community Cloud

1. Push the repository to GitHub.
2. Sign in to Streamlit Community Cloud with GitHub.
3. Choose **Create app**.
4. Select the `RajasthanAssistantNerd` repository and the `main` branch.
5. Set the main file path to `streamlit_app.py`.
6. Deploy.

No secrets, backend URL, database, or CORS settings are required.

Vercel is designed primarily for frontend/serverless applications and is not the simplest host for Streamlit. Streamlit Community Cloud is the recommended POC host.

### Optional Render deployment

If Streamlit Community Cloud is unavailable, create a Render web service from the repository root with:

```text
Build command: pip install -r requirements.txt
Start command: streamlit run streamlit_app.py --server.address 0.0.0.0 --server.port $PORT
```

## Optional FastAPI and React development

The earlier split implementation remains available for RAG/API experiments.

Backend:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

React frontend, if Node.js is installed:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

These services are not required for the Streamlit deployment.

## Next milestones

1. Complete page-level official verification for 10 schemes.
2. Add passing/failing/missing tests for every verified rule.
3. Add Hindi UI copy using the existing localized fields.
4. Add RAG only for official explanations and application guidance.
5. Test stale/conflicting retrieval, claim verification, and source-version regression behavior.
6. Conduct usability testing with synthetic scenarios before collecting any real user data.
