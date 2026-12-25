# Git Familiar

Paste a public GitHub repo and get to know its code: an onboarding map, plus a chat whose answers
point to the exact files and lines.

> **In progress.** So far, the backend can download a public repo, pick the files worth reading,
> split them into chunks with exact line numbers, save them and search them by meaning.
> The website only shows whether the server is running.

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

## How it's organized

- `backend/core/` holds the logic: downloading a repo and choosing its files, and later searching and
  answering. It knows nothing about the web, so other tools can use it too.
- `backend/app/` is the API, a thin layer on top.
- `frontend/` is the website.

## Try the download

From `backend/`, this shows which files of a repo are kept and why the others are skipped:

```bash
.venv/bin/python -m scripts.fetch_repo https://github.com/pallets/flask
```

This shows the chunks that will be searched and cited. Add a path to print the chunks of one file:

```bash
.venv/bin/python -m scripts.show_chunks https://github.com/pallets/flask src/flask/app.py
```

This saves a repo with its chunks. It uses `backend/local.db`, or Turso (SQLite in the cloud) if
that is set in `backend/.env`:

```bash
.venv/bin/python -m scripts.save_repo https://github.com/pallets/flask
```

## Try the search

This needs a free [Gemini API key](https://aistudio.google.com/apikey). Copy `backend/.env.example`
to `backend/.env` and add the key there. After saving a repo as above, turn its chunks into vectors:

```bash
.venv/bin/python -m scripts.embed_repo pallets/flask
```

Every chunk uses one request of Gemini's free quota, so large repos take several minutes. You can stop
and go on later. Then search:

```bash
.venv/bin/python -m scripts.search_repo pallets/flask "how are templates rendered?"
```

## Tests

From `backend/`:

```bash
.venv/bin/pytest
```

From `frontend/`:

```bash
npm run lint && npm test && npm run build
```
