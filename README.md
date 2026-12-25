# Git Familiar

Paste a public GitHub repo and get to know its code: an onboarding map, plus a chat whose answers
point to the exact files and lines.

> **In progress.** You can paste a repo, watch it being read and ask questions about it. Every claim in an
> answer links to the exact lines behind it. Still to come: a live demo and the onboarding map.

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

Open http://localhost:5173 and paste a repo. Its page has the same address as on GitHub, such as
http://localhost:5173/pallets/flask.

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

## Index a repo

This needs a free [Gemini API key](https://aistudio.google.com/apikey). Copy `backend/.env.example`
to `backend/.env`, add the key there and restart the backend. Then paste a repo on the website, or use
the API directly at http://localhost:8000/docs.

Or index it from the terminal, from `backend/`:

```bash
.venv/bin/python -m scripts.index_repo pallets/click
```

Every chunk uses one request of Gemini's free quota, so large repos take several minutes. If it is
interrupted, start the same repo again and it goes on where it stopped. The result is saved in
`backend/local.db`, or in Turso (SQLite in the cloud) if that is set in `backend/.env`.

## Ask a question

On the repo's page on the website. Click a citation to see the lines in their file. You can also ask from
the terminal:

```bash
.venv/bin/python -m scripts.ask_repo pallets/click "how are options parsed?"
```

To see only which code is closest to a question, without an answer:

```bash
.venv/bin/python -m scripts.search_repo pallets/click "how are options parsed?"
```

## How it avoids making things up

- Gemini only sees code that was found in the repo, and is told to say so if that doesn't answer the
  question.
- Plain code then checks every claim. Its citations must point to lines that Gemini was given, and
  every name in `backticks` must appear in that code. Anything else is not shown.
- If nothing passes, the search is reworded and tried once more. After that, the answer is "not found".

These checks prove that a citation is real, not that the lines support the claim.

## Tests

From `backend/`:

```bash
.venv/bin/pytest
```

From `frontend/`:

```bash
npm run lint && npm test && npm run build
```
