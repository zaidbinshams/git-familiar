/** Shows `names` in backticks as code. Everything else stays plain text. */
export default function RichText({ text }: { text: string }) {
  return text
    .split(/`([^`]+)`/)
    .map((part, index) => (index % 2 === 1 ? <code key={index}>{part}</code> : part))
}
