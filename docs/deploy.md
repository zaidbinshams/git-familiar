# Deploying for free

```
visitor → Cloudflare Pages (the website, plus functions/api: region check)
              → Render (the backend in Docker) → GitHub, Gemini API and Turso (saved repos)
```

Both redeploy on every push to `main`. Neither needs a payment card.

**Good to know**

- Render's free server sleeps after 15 minutes without visitors and takes about half a minute to wake.
  While it sleeps, Render refuses many requests at once, above all those that come through Cloudflare, and
  they don't wake it. So every page calls `/api/health` as soon as it opens, in turn through Cloudflare and
  directly from the visitor's browser, until one gets through. This shows the backend's address to
  visitors, but everything else there needs the proxy secret.
  Repos that were being read stop there. Finished parts are kept, and an open page carries on by itself.
- Use a separate Gemini project for the demo. Gemini counts its limits per project, so visitors then don't
  use up your own quota.
- Keep billing **off** for that project. It then can't cost money.

## 1. Create the keys

1. **Gemini:** create a new project and key in [Google AI Studio](https://aistudio.google.com/apikey).
2. **Proxy secret:** a random password shared by Cloudflare and Render. Create one with:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. **Turso:** in the [Turso dashboard](https://app.turso.tech), create a database for this app in the
   region closest to your Render server. Copy its URL (it starts with `libsql://`) and create a token
   with read and write access. Choose a token that doesn't expire, or note the date: once it expires,
   no repo can be opened. The app creates its own tables on first use.

Paste these straight into the dashboards below. They never go into the repo.

## 2. Backend on Render

1. **New → Web Service**, then choose this repo.
2. Settings:

   | Setting | Value |
   | --- | --- |
   | Language | Docker |
   | Branch | `main` |
   | Root Directory | `backend` |
   | Instance type | Free |
   | Health Check Path | `/api/health` |
   | Auto-Deploy | After CI checks pass |

3. Environment variables:

   | Name | Value |
   | --- | --- |
   | `GEMINI_API_KEY` | the demo's Gemini key |
   | `PROXY_SECRET` | the proxy secret |
   | `TURSO_DATABASE_URL` | the database URL |
   | `TURSO_AUTH_TOKEN` | the database token |
   | `GITHUB_TOKEN` | optional, see `backend/.env.example`: more searches for open issues |

4. Create the service. When it is live, check these two addresses:
   - `https://<service>.onrender.com/api/health` shows `{"status":"ok"}`
   - `https://<service>.onrender.com/api/repos/pallets/flask` shows `"code":"forbidden"`. That is right:
     only the website may use the API.

## 3. Website on Cloudflare Pages

1. **Workers & Pages → Create → Pages → Connect to Git**, then choose this repo.
2. Settings:

   | Setting | Value |
   | --- | --- |
   | Project name | becomes `<name>.pages.dev` |
   | Production branch | `main` |
   | Framework preset | None |
   | Build command | `npm ci && npm run build` |
   | Build output directory | `dist` |
   | Root directory (advanced) | `frontend` |

3. Variables and secrets, for Production:

   | Name | Type | Value |
   | --- | --- | --- |
   | `NODE_VERSION` | Text | `24` |
   | `BACKEND_URL` | Text | `https://<service>.onrender.com` |
   | `PROXY_SECRET` | Secret | the same proxy secret as on Render |

4. Save and deploy. After changing a variable later, redeploy for it to take effect.

## 4. Read the example repos

The home page links to a few examples, listed in `frontend/src/examples.ts`. Open each one on the live
site once and press **Read this repo**. Keep the page open until it is done, so that the server stays
awake. Together they have about 590 parts, which fits in one day's limit of 800.

They stay saved in Turso, so visitors can ask questions about them at once.

## 5. Check the live site

1. Open the home page, wait a minute, then open `https://<name>.pages.dev/api/health`.
2. Open an example, ask a question and click a citation.
3. Reload the page of a repo, such as `https://<name>.pages.dev/pallets/flask`.
4. If you have a VPN, connect through Germany and paste a repo. You should read that the demo may not be
   offered there.

## When something is wrong

| You see | Likely cause |
| --- | --- |
| "Please use the website." on the website itself | `PROXY_SECRET` differs between Render and Cloudflare |
| "The server is still asleep" | `BACKEND_URL` is wrong, or the backend doesn't start. Open its own `/api/health` and look at Render's log |
| The page loads but `/api/health` shows the website | The root directory isn't `frontend`, so `functions/` wasn't found |
| "Saved repos are not available right now." | The Turso URL or token is wrong or expired. Render's log says which |
| Repos are gone after a while | `TURSO_DATABASE_URL` is missing, so they were saved on Render's own disk, which is wiped |
| "Today's free AI quota for reading repos is used up." | The daily limit was reached. Questions still work, and reading can go on the next day |

## Removing a saved repo

Put the Turso URL and token in `backend/.env` for a moment, then run this from `backend/`:

```bash
.venv/bin/python -m scripts.delete_repo owner/name
```

Take them out again afterwards, so that local repos go back to being saved in `backend/local.db`.

## Trying the production setup on your computer

```bash
docker build -t git-familiar backend
```

```bash
docker run --rm -p 8000:8000 --env-file backend/.env git-familiar
```
