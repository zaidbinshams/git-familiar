# Git Familiar

Get to know any public GitHub repo. Paste a link and get an overview of the code, a guide for newcomers, and
a chat that shows the exact lines behind every answer.

**[Try it live](https://gitfamiliar.pages.dev)** · no login, no setup

![Opening a repo, looking at its architecture, asking a question and opening the cited lines](docs/demo.gif)

The free server sleeps when nobody visits, so the first page can take a minute or two.

## What it does

- **Overview:** languages, where the program starts, what it's built with, how to run it and how the folders
  are organized. Plain code finds all of this, without AI.
- **Guide:** what the project does, how it fits together, its key parts and what to read first. It has its
  own link to share.
- **Architecture:** a diagram of the main parts. AI groups and names them, but every arrow is backed by a line
  of code where one part uses the other.
- **Chat:** ask about the code. Click a citation to see the lines, or open them on GitHub.
- **First contribution:** open issues that nobody is assigned to, and where to begin with the one you pick.

## How it works

```mermaid
flowchart LR
    A[Repo from GitHub] --> B[Keep code and docs,<br>skip junk]
    B --> C[Split into chunks<br>with line numbers]
    C --> D[Gemini embeddings,<br>saved in SQLite]
    Q[Question] --> S[Search by meaning<br>and by keywords]
    D --> S
    S --> W[Gemini writes claims<br>with citations]
    W --> V{Checked<br>by code}
    V -->|passes| R[Answer]
    V -.->|nothing passes:<br>reword once| S
    V -->|still nothing| N[Not found]
```

1. **Read:** the repo is downloaded as one archive. Dependencies, build output, lockfiles and other junk are
   left out.
2. **Search:** FAISS finds the chunks closest in meaning, and a small keyword search adds those that share
   the exact words of the question.
3. **Answer:** a LangGraph loop has Gemini write an answer in a fixed structure, checks it, and tries once
   more if nothing holds up.

## How it avoids making things up

- Gemini only gets code from the repo, and is told to say so if that doesn't answer the question.
- Every claim needs a citation. Plain code checks that the cited lines exist and were among those that
  Gemini was given.
- Every name in `backticks` must appear in that code.
- Claims that fail are not shown. If none is left, the answer is "not found".

Guides and contribution plans go through the same checks. They prove that a citation is real, but not that
the lines support the claim. So that was measured.

## How good are the answers?

36 questions about four real repos, with the expected answers looked up in the code first:

| | Questions | Good answers |
| --- | --- | --- |
| The repo has the answer | 28 | 26 right |
| The repo has no answer | 8 | 5 correctly refused |

The other 5 were incomplete, or said "it doesn't do that" instead of "not found". None of the 44 claims was
false, and for 41 of them the cited lines show everything the claim says.

The evaluation also led to better search: before, 26 of the 36 were good, now it is 31. In four guides, 53 of
55 claims were right. [The method, every question and the limits of this test](docs/evaluation.md)

### Why the arrows can be trusted

A wrong arrow misleads more than a wrong sentence, so Gemini doesn't get to invent any. Plain code first finds
which files really use each other: a line of one contains a name that the other defines, or the address of
its web route. Gemini groups files into boxes and words the arrows, and each arrow must be backed by such a
line. In diagrams of seven real repos, all 34 arrows showed a real connection.
([`links.py`](backend/core/diagram/links.py))

## Built with

| Part | Technology |
| --- | --- |
| Website | React, TypeScript, Vite, React Router, on Cloudflare Pages |
| API | Python, FastAPI, Pydantic, in Docker on Render, with OpenAPI docs |
| AI | Gemini for embeddings and structured output, LangGraph, FAISS |
| Database | SQLite locally, Turso (SQLite in the cloud) once deployed |
| Tests | pytest and Vitest, run by GitHub Actions on every push |

Some details worth a look:

- **Free tiers:** every chunk counts toward Gemini's 1,000 embeddings a day. Reading a repo is paced, can be
  interrupted, and goes on where it stopped. An update only embeds the chunks that changed.
  ([`indexing.py`](backend/core/indexing.py))
- **Untrusted input:** repos and issues come from strangers. Archives have size limits, code is never run,
  and prompts treat the text as material and not as instructions. ([`archive.py`](backend/core/ingest/archive.py),
  [`prompt.py`](backend/core/answers/prompt.py))
- **A core without the web:** all logic is in [`backend/core/`](backend/core), which doesn't know FastAPI. The
  scripts for the terminal use it too, and a test keeps it that way.

## Run it locally

You need Python 3.14, Node 24 and a free [Gemini API key](https://aistudio.google.com/apikey).

Start the backend (http://localhost:8000, with API docs at `/docs`):

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env    # then add your GEMINI_API_KEY
.venv/bin/uvicorn app.main:app --reload
```

Start the website (http://localhost:5173) in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The tests need no key and no internet:

```bash
cd backend && .venv/bin/pytest
```

```bash
cd frontend && npm run lint && npm test && npm run build
```

More: [scripts and limits](docs/development.md) · [deploy it for free](docs/deploy.md)

## Limits

- Repos can have up to about 1 MB of code. Docs and tests are left out first if there is too much.
- Each question stands alone. Earlier ones are not remembered.
- Everything runs on free tiers. When the AI quota for the day is used up, no more repos can be read until
  the next day.
- The demo uses Google's free AI tier, which may not be offered in the EEA, Switzerland or the UK, so
  visitors from there are turned away.

## License

[MIT](LICENSE)
