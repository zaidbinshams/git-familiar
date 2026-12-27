// The page of a guide. Sites that show a preview of a link don't run our JavaScript, so
// the title has to be in the page already. This only names the repo: it doesn't ask the
// backend, so it can answer everywhere, also while the free server sleeps.

interface Context {
  request: Request
  env: { ASSETS: { fetch: (url: URL) => Promise<Response> } }
  params: { owner: string; name: string }
}

// The same characters as on GitHub. None of them has a meaning in HTML.
const SAFE_NAME = /^[A-Za-z0-9._-]{1,100}$/

export async function onRequest({ request, env, params }: Context): Promise<Response> {
  const page = await env.ASSETS.fetch(new URL('/', request.url))
  const { owner, name } = params
  if (!SAFE_NAME.test(owner) || !SAFE_NAME.test(name)) return page

  const title = `A guide to ${owner}/${name}`
  const description =
    'What the project does, how it fits together and what to read first, with links to the exact lines.'
  const html = (await page.text())
    .replace(/<title>[^<]*<\/title>/, `<title>${title} · Git Familiar</title>`)
    .replace(/(<meta property="og:title" content=")[^"]*/, `$1${title}`)
    .replace(/(<meta property="og:description" content=")[^"]*/, `$1${description}`)
    .replace(/(<meta\s+name="description"\s+content=")[^"]*/, `$1${description}`)
  return new Response(html, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })
}
