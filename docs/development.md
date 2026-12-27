# Scripts and limits

How to try each part from the terminal, and which limits there are. For the setup, see the
[README](../README.md).

## How it's organized

- `backend/core/` holds the logic. It knows nothing about the web, so other tools can use it too.

  | Folder or file | What it does |
  | --- | --- |
  | `ingest/` | downloads a repo and chooses its files |
  | `chunking.py`, `indexing.py`, `storage.py` | split the files, embed the chunks and save them |
  | `search.py`, `keywords.py` | find the chunks for a question |
  | `answers/` | write and check answers |
  | `overview/`, `guide/`, `diagram/`, `contribute/` | the other parts of a repo's page |
  | `providers/` | Gemini, behind a small interface |

- `backend/app/` is the API, a thin layer on top.
- `frontend/` is the website. `frontend/functions/` runs on Cloudflare and passes API calls on to the backend.

## Scripts

Run them from `backend/`. The first three need no key and save nothing.

| Command | What it shows |
| --- | --- |
| `.venv/bin/python -m scripts.fetch_repo pallets/flask` | which files are kept, and why others are skipped |
| `.venv/bin/python -m scripts.show_chunks pallets/flask src/flask/app.py` | the chunks of a file, or of all files without the path |
| `.venv/bin/python -m scripts.show_overview pallets/flask` | the overview |

This one reads a repo and saves it:

```bash
.venv/bin/python -m scripts.index_repo pallets/click
```

Every chunk uses one request of Gemini's free quota, so large repos take several minutes. If it is
interrupted, start the same repo again and it goes on where it stopped. The result is saved in
`backend/local.db`, or in Turso if that is set in `backend/.env`.

After that, these work for the repo:

| Command | What it does |
| --- | --- |
| `.venv/bin/python -m scripts.search_repo pallets/click "how are options parsed?"` | shows the closest code, without an answer |
| `.venv/bin/python -m scripts.ask_repo pallets/click "how are options parsed?"` | answers a question |
| `.venv/bin/python -m scripts.write_guide pallets/click` | writes a guide |
| `.venv/bin/python -m scripts.draw_diagram pallets/click` | lists the boxes and arrows of a diagram |
| `.venv/bin/python -m scripts.plan_issue pallets/click` | lists open issues; add a number to plan one |
| `.venv/bin/python -m scripts.evaluate` | runs the [evaluation](evaluation.md) |

To remove a repo, see [Removing a saved repo](deploy.md#removing-a-saved-repo).

## Limits

These keep a public demo within the free tiers. Change them in `backend/.env`, where
[`.env.example`](../backend/.env.example) explains every setting.

| Limit | Default |
| --- | --- |
| New repos per visitor | 5 an hour |
| New guides per visitor | 5 an hour |
| New diagrams per visitor | 5 an hour |
| Questions and contribution plans per visitor | 30 an hour |
| Parts read, for everyone together | 800 a day, so that questions keep working |
| Before a saved repo can be checked for new code | 24 hours |

Visitors are told apart by their IP address, which is kept in memory for up to an hour.

GitHub allows 10 searches for issues a minute without a token. An optional `GITHUB_TOKEN` raises that to 30.
