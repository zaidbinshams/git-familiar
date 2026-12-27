# Git Familiar

Paste a public GitHub repo and get to know its code: an onboarding map, plus a chat whose answers
point to the exact files and lines.

**[Try it live](https://gitfamiliar.pages.dev)**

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
- `frontend/` is the website. `frontend/functions/` runs on Cloudflare and passes API calls on to the
  backend.

To put it online for free, see [docs/deploy.md](docs/deploy.md).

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

A saved repo is reused, so opening it again costs nothing. Once it is a day old, its page offers to check
for new code. Only the parts that changed are read again, and the old version stays usable until the new
one is ready.

## Limits

These keep a public demo within the free tiers. Change them in `backend/.env`.

| Limit | Default |
| --- | --- |
| New repos per visitor | 5 an hour |
| New guides per visitor | 5 an hour |
| Questions and contribution plans per visitor | 30 an hour |
| Parts read, for everyone together | 800 a day, so that questions keep working |

Visitors are told apart by their IP address, which is kept in memory for up to an hour.

## The overview

Beside the chat, the page of a repo shows its languages, where it starts, what it is built with, how to run
it and how its folders are organized. It is already there while the repo is still being read.

Plain code finds all of this, without AI. It reads package files such as `package.json`, `pyproject.toml`
and `go.mod`, the commands in the README, and typical starting points such as `func main()`. It only names
well-known frameworks, and shows commands exactly as the repo wrote them. To see it in the terminal, without
a Gemini key:

```bash
.venv/bin/python -m scripts.show_overview pallets/flask
```

## The guide

One click has Gemini write a guide for someone new to the repo: what it does, how it fits together, its key
parts and what to read first. It takes about 10 seconds and is saved for everyone, until the repo is updated.

Plain code picks what Gemini gets to see: the README, package files, the places where programs start, the
code that handles requests or commands, and the files that most others import. The guide then goes through
the same checks as an answer. To write one in the terminal, for a repo that has been indexed:

```bash
.venv/bin/python -m scripts.write_guide pallets/click
```

## A first contribution

Another click finds up to six open issues that nobody is assigned to. Those with a label such as "good first
issue" come first. For the issue you pick, Gemini gets its text and the code that fits it, and suggests which
files to read and where to begin. It checks first whether the issue asks for a change at all: questions get
no plan. The plan goes through the same checks as an answer, and the page says that it is only a suggestion.

```bash
.venv/bin/python -m scripts.plan_issue gorilla/mux
.venv/bin/python -m scripts.plan_issue gorilla/mux 781
```

GitHub allows 10 of these searches a minute without a token. An optional `GITHUB_TOKEN` in `backend/.env`
raises that to 30.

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

- The code is searched by meaning and by keywords, so that Gemini gets the parts that matter.
- Gemini only sees code that was found in the repo, and is told to say so if that doesn't answer the
  question.
- Plain code then checks every claim. Its citations must point to lines that Gemini was given, and
  every name in `backticks` must appear in that code. Anything else is not shown.
- If nothing passes, the search is reworded and tried once more. After that, the answer is "not found".

These checks prove that a citation is real, not that the lines support the claim. That was measured
instead.

## How good are the answers?

36 questions about four real repos, with expected answers looked up in the code first:

| | Questions | Good answers |
| --- | --- | --- |
| The repo has the answer | 28 | 26 right |
| The repo has no answer | 8 | 5 correctly refused |

The 5 misses were incomplete, or said "it doesn't do that" instead of "not found". None of the 44 claims
was false, and for 41 of them the cited lines show everything the claim says.
[Every question, the method and what changed because of it](docs/evaluation.md)

Four guides were checked the same way: 53 of their 55 claims were right, and 2 had a wrong detail. Of 13
real issues, 9 got a plan that led to the right code, and the 4 that were questions got none.

## Tests

From `backend/`:

```bash
.venv/bin/pytest
```

From `frontend/`:

```bash
npm run lint && npm test && npm run build
```
