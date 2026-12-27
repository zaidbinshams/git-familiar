export default function PrivacyNote() {
  return (
    <details className="privacy">
      <summary>Privacy and limits</summary>
      <ul>
        <li>
          Only public repos are read, and you never sign in. A saved copy of the code is kept, so
          that answers can show the lines they are based on. If the repo is no longer public when
          someone checks it for new code, the copy is deleted.
        </li>
        <li>
          The code and your questions go to Google's Gemini API. This demo uses its free tier: Google
          may use what is sent, and the answers, to improve its products, and people at Google may
          read them. Don't put anything private in a question.
        </li>
        <li>
          Google's terms don't allow this free tier to be offered in the EEA, Switzerland or the UK,
          so visitors from there are turned away. You must be 18 or older.
        </li>
        <li>
          Your questions are not saved. The hosts, Cloudflare and Render, process your IP address to
          deliver the site. To limit new repos, guides, diagrams and questions per visitor, the
          server also remembers it for up to an hour, in memory only.
        </li>
        <li>
          To have a repo of yours removed, open an{' '}
          <a href="https://github.com/zaidbinshams/git-familiar/issues">issue on GitHub</a>.
        </li>
      </ul>
    </details>
  )
}
