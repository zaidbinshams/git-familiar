/** The familiar. Only decoration, so screen readers skip it. */
export default function Cat({ isAsleep = false }: { isAsleep?: boolean }) {
  return (
    <svg className="cat" viewBox="0 0 64 60" aria-hidden="true">
      <path className="cat-tail" d="M44 56c14 1 16 8 10 17" />
      <path d="M17 60c-3-17 4-28 15-28s18 11 15 28z" />
      <path d="M17 7l10 8c3-1 7-1 10 0l10-8 1 18c0 9-7 14-16 14s-16-5-16-14z" />
      {isAsleep ? (
        <path className="cat-lids" d="M21 25q4 4 8 0M35 25q4 4 8 0" />
      ) : (
        <g className="cat-eyes">
          <ellipse cx="25" cy="24" rx="4" ry="4.5" />
          <ellipse cx="39" cy="24" rx="4" ry="4.5" />
          <path className="cat-pupils" d="M25 21v6M39 21v6" />
        </g>
      )}
    </svg>
  )
}
