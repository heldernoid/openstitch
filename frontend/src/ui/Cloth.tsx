import type { ReactElement } from 'react'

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
