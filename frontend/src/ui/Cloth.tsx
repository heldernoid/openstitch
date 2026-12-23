import type { ReactElement } from 'react'

const TILE = 264
const MID = TILE / 2

const around = (n: number, make: (angle: number, i: number) => ReactElement) =>
  Array.from({ length: n }, (_, i) => make((360 / n) * i, i))

/** One repeat of a printed cloth: a big flower in the middle, quarter flowers at the corners. */
function Flower({ x, y, big }: { x: number; y: number; big: boolean }): ReactElement {
  const s = big ? 1 : 0.62
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <circle r="98" fill="var(--cloth-night)" />
      {around(28, (a) => (
        <circle key={a} cx="0" cy="-88" r="4.2" fill="var(--cloth-light)" transform={`rotate(${a})`} />
      ))}
      {around(12, (a) => (
        <path key={a} d="M0-78C15-62 15-40 0-26-15-40-15-62 0-78z" fill="var(--cloth-motif)" stroke="var(--cloth-light)" strokeWidth="2.5" transform={`rotate(${a})`} />
      ))}
      {around(12, (a) => (
        <path key={a} d="M0-66C6-57 6-47 0-39-6-47-6-57 0-66z" fill="var(--cloth-yolk)" transform={`rotate(${a})`} />
      ))}
      {around(12, (a) => (
        <circle key={a} cx="0" cy="-70" r="3.4" fill="var(--cloth-yolk)" transform={`rotate(${a + 15})`} />
      ))}
      <circle r="26" fill="var(--cloth-ground)" stroke="var(--cloth-light)" strokeWidth="2.5" />
      {around(8, (a) => (
        <path key={a} d="M0-20L5-8H-5z" fill="var(--cloth-yolk)" transform={`rotate(${a})`} />
      ))}
      <circle r="6.5" fill="var(--cloth-motif)" />
    </g>
  )
}

export function Cloth(): ReactElement {
  return (
    <svg className="cloth" aria-hidden="true">
      <defs>
        <pattern id="cloth" width={TILE} height={TILE} patternUnits="userSpaceOnUse">
          <rect width={TILE} height={TILE} fill="var(--cloth-ground)" />
          {[0, 1, 2, 3].map((q) => (
            <g key={q} transform={`rotate(${q * 90} ${MID} ${MID})`}>
              {[0, 1, 2, 3, 4].map((i) => (
                <circle key={i} cx={MID + (i - 2) * 11} cy={8 + Math.abs(i - 2) * 5} r="2.6" fill="var(--cloth-light)" />
              ))}
            </g>
          ))}
          {[
            [0, 0],
            [TILE, 0],
            [0, TILE],
            [TILE, TILE],
          ].map(([x, y]) => (
            <Flower key={`${x}-${y}`} x={x} y={y} big={false} />
          ))}
          <Flower x={MID} y={MID} big />
        </pattern>
        <pattern id="cloth-edge" width="33" height="44" patternUnits="userSpaceOnUse">
          <rect width="33" height="44" fill="var(--cloth-motif)" />
          <path d="M0 44L16.5 12 33 44z" fill="var(--cloth-light)" />
          <path d="M7 44L16.5 26 26 44z" fill="var(--cloth-night)" />
          <rect width="33" height="6" fill="var(--cloth-yolk)" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#cloth)" />
      <svg y="100%" overflow="visible">
        <rect y="-44" width="100%" height="44" fill="url(#cloth-edge)" transform="translate(0 0)" />
      </svg>
    </svg>
  )
}

export function Mark({ size = 24 }: { size?: number }): ReactElement {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      <rect x="1" y="1" width="22" height="22" rx="6" fill="var(--cloth-motif)" />
      <path d="M5 15.5c3.5 0 3-7 7-7s3.5 7 7 7" fill="none" stroke="var(--cloth-light)" strokeWidth="2.2" strokeLinecap="round" strokeDasharray="3.6 3" />
    </svg>
  )
}

/** The running stitch around a patch. */
export function Thread({ radius = 12 }: { radius?: number }): ReactElement {
  return (
    <svg className="thread" aria-hidden="true">
      <rect rx={radius} />
    </svg>
  )
}
