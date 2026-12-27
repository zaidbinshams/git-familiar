// @vitest-environment node
// Tests for functions/guide/[owner]/[name].ts, with the real index.html.
import { expect, test } from 'vitest'
import { onRequest } from '../functions/guide/[owner]/[name]'
import PAGE from '../index.html?raw'

async function open(owner: string, name: string): Promise<string> {
  const requested: string[] = []
  const response = await onRequest({
    request: new Request('https://site.example/guide/x/y'),
    env: {
      ASSETS: {
        fetch: async (url) => {
          requested.push(String(url))
          return new Response(PAGE)
        },
      },
    },
    params: { owner, name },
  })
  expect(requested).toEqual(['https://site.example/'])
  return response.text()
}

test('the preview of a shared link names the repo', async () => {
  const html = await open('pallets', 'flask')

  expect(html).toContain('<title>A guide to pallets/flask · Git Familiar</title>')
  expect(html).toContain('<meta property="og:title" content="A guide to pallets/flask" />')
  expect(html.match(/What the project does, how it fits together/g)).toHaveLength(2)
  expect(html).toContain('<div id="root"></div>') // Everything else stays
  expect(html).toContain('og:image')
})

test.each([
  ['"><script>alert(1)</script>', 'x'],
  ['x', "$1'<b>"],
  ['', 'x'],
])('anything that is no GitHub name leaves the page as it is', async (owner, name) => {
  expect(await open(owner, name)).toBe(PAGE)
})
