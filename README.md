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
