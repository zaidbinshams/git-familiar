# Git Familiar

Paste a public GitHub repo and get to know its code: an onboarding map, plus a chat whose answers
point to the exact files and lines.

> **In progress.** So far there is only the skeleton: an API with a health check and a page that
> calls it.

## Run it locally

You need Python 3.14 and Node 24.

**Backend**, from `backend/`:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
```

The API runs on http://localhost:8000, with interactive docs at http://localhost:8000/docs.

**Frontend**, from `frontend/` in a second terminal:

```bash
npm install
npm run dev
```

Open http://localhost:5173.

## Tests

From `backend/`:

```bash
.venv/bin/pytest
```

From `frontend/`:

```bash
npm run lint && npm test && npm run build
```
