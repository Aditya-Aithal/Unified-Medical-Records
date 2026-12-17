import React from 'react';

const ICON_PATHS = {
  patients: (
    <>
      <circle cx="14" cy="10" r="4.5" />
      <path d="M5 24c0-5 4-8 9-8s9 3 9 8" />
    </>
  ),
  review: (
    <>
      <rect x="4" y="5" width="20" height="18" />
      <path d="M9 14.5l3.5 3.5 7-8" />
    </>
  ),
  audit: (
    <path d="M7 3h10l5 5v17H7z M17 3v5h5 M11 14h8 M11 18h8" />
  ),
  users: (
    <>
      <circle cx="11" cy="10" r="3.5" />
      <circle cx="20" cy="12" r="2.5" />
      <path d="M4 23c0-4 3-6 7-6s7 2 7 6 M19 18c3 0 5 2 5 5" />
    </>
  ),
  upload: <path d="M14 19V5 M8 11l6-6 6 6 M5 20v4h18v-4" />,
  alert: <path d="M14 4l11 19H3z M14 11v6 M14 20v1" />,
  trend: <path d="M3 22l7-8 5 4 10-12 M18 6h7v7" />,
  doc: <path d="M7 3h10l5 5v17H7z M17 3v5h5" />,
  search: (
    <>
      <circle cx="12" cy="12" r="7" />
      <path d="M17.5 17.5L24 24" />
    </>
  ),
  plus: <path d="M14 5v18 M5 14h18" />,
  close: <path d="M6 6l16 16 M22 6L6 22" />,
  clock: (
    <>
      <circle cx="14" cy="14" r="10" />
      <path d="M14 8v6l4 3" />
    </>
  ),
  lock: (
    <>
      <rect x="6" y="13" width="16" height="11" />
      <path d="M9 13V9a5 5 0 0110 0v4" />
    </>
  ),
  retry: <path d="M23 12a9 9 0 10 .5 5 M23 5v7h-7" />,
  check: <path d="M5 14.5l6 6L23 8" />,
  arrow: <path d="M4 14h19 M16 7l7 7-7 7" />,
  out: <path d="M11 4H5v20h6 M10 14h14 M19 9l5 5-5 5" />,
  list: <path d="M4 8h20 M4 14h20 M4 20h14" />,
  edit: <path d="M5 23l1-6L19 4l4 4L10 22z M16 7l4 4" />,
  key: (
    <>
      <circle cx="9" cy="14" r="5" />
      <path d="M14 14h11 M21 14v5 M25 14v3" />
    </>
  ),
  inbox: <path d="M3 15l4-10h14l4 10v8H3z M3 15h6l1 3h8l1-3h6" />,
  hospital: (
    <>
      <rect x="5" y="6" width="18" height="17" />
      <path d="M14 10v8 M10 14h8 M11 23v-4h6v4" />
    </>
  ),
  ban: (
    <>
      <circle cx="14" cy="14" r="10" />
      <path d="M7 21L21 7" />
    </>
  ),
};

/** App mark: a pulse line on the signal square. Size comes from the class. */
export function LogoMark({ className = 'w-6 h-6' }) {
  return (
    <svg className={`${className} shrink-0`} viewBox="0 0 24 24" aria-hidden="true">
      <rect width="24" height="24" fill="#CF3410" />
      <polyline
        points="3,13 8,13 10.5,6.5 14,18 16.5,11.5 21,11.5"
        fill="none"
        stroke="#FBF8F2"
        strokeWidth="2"
        strokeLinecap="square"
        strokeLinejoin="miter"
      />
    </svg>
  );
}

export function CWIcon({ name, className = 'w-5 h-5' }) {
  return (
    <svg
      className={`${className} shrink-0`}
      viewBox="0 0 28 28"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="square"
      strokeLinejoin="miter"
      aria-hidden="true"
    >
      {ICON_PATHS[name] || null}
    </svg>
  );
}

const CHIP_STYLES = {
  ok: 'text-ok bg-ok-tint border-ok',
  hi: 'text-signal-ink bg-signal-wash border-signal',
  wn: 'text-warn bg-warn-tint border-warn-mark',
  mute: 'text-ink-2 border-rule-2',
  ink: 'text-paper bg-ink border-ink',
  sol: 'text-paper-2 bg-signal border-signal',
};

export function Chip({ kind = 'mute', children, className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 border text-label leading-[18px] px-2 rounded ${
        CHIP_STYLES[kind] || CHIP_STYLES.mute
      } ${className}`}
    >
      {children}
    </span>
  );
}

export function StatusChip({ status }) {
  switch (status) {
    case 'processing':
      return (
        <Chip kind="wn">
          <span className="w-2 h-2 rounded-full bg-warn-mark pulse" />
          Processing
        </Chip>
      );
    case 'done':
    case 'confirmed':
    case 'approved':
      return (
        <Chip kind="ok">
          <CWIcon name="check" className="w-3 h-3" />
          {status}
        </Chip>
      );
    case 'failed':
    case 'denied':
      return (
        <Chip kind="hi">
          <CWIcon name="alert" className="w-3 h-3" />
          {status}
        </Chip>
      );
    case 'edited':
      return <Chip kind="ink">edited</Chip>;
    case 'pending':
      return (
        <Chip kind="wn">
          <span className="w-2 h-2 rounded-full bg-warn-mark pulse" />
          pending
        </Chip>
      );
    default:
      return <Chip kind="mute">{status || 'unreviewed'}</Chip>;
  }
}

export function ConfidenceMeter({ confidence, withNum = true }) {
  const pct = Math.round((Number(confidence) || 0) * 100);
  const on = Math.round(pct / 20);
  const low = pct < 80;
  const heights = [6, 9, 12, 15, 18];

  return (
    <span className="inline-flex items-center gap-2">
      <span
        className="inline-flex items-end gap-[3px] h-[18px]"
        role="img"
        aria-label={`Extraction confidence ${pct} percent${low ? ', low' : ''}`}
      >
        {heights.map((h, i) => (
          <i
            key={h}
            className={`block w-[5px] ${
              i < on ? (low ? 'bg-warn-mark' : 'bg-ink') : 'bg-rule-2'
            }`}
            style={{ height: `${h}px` }}
          />
        ))}
      </span>
      {withNum && (
        <span
          className={`text-[12px] tnum ${
            low ? 'text-warn font-semibold' : 'text-ink-3'
          }`}
        >
          {pct}%{low ? ' · low' : ''}
        </span>
      )}
    </span>
  );
}

export function RangeRuler({ value, low, high, width = 130 }) {
  if (typeof value !== 'number' || (low == null && high == null)) return null;
  const lo = low != null ? low : 0;
  const hi = high != null ? high : Math.max(value * 1.2, lo + 10);
  const span = Math.max(hi - lo, 1);
  const min = Math.min(value, lo) - span * 0.35;
  const max = Math.max(value, hi) + span * 0.35;
  const denom = max - min || 1;
  const x = (z) => 4 + ((z - min) / denom) * (width - 8);
  const outLow = low != null && value < low;
  const outHigh = high != null && value > high;
  const out = outLow || outHigh;
  const lim = outHigh ? hi : lo;

  return (
    <svg
      width={width}
      height="32"
      viewBox={`0 0 ${width} 32`}
      role="img"
      aria-label={`Value ${value} against reference ${low ?? 'below'} to ${high ?? 'above'}`}
    >
      <rect
        x={x(lo)}
        y="14"
        width={Math.max(4, x(hi) - x(lo))}
        height="12"
        fill="#D5E8E0"
      />
      <line x1="0" y1="26" x2={width} y2="26" stroke="#16140F" strokeWidth="1.5" />
      {Array.from({ length: 12 }, (_, i) => {
        const tx = 4 + (i * (width - 8)) / 11;
        return (
          <line
            key={i}
            x1={tx}
            y1="22"
            x2={tx}
            y2={i % 11 ? 26 : 28}
            stroke="#16140F"
            strokeOpacity=".55"
          />
        );
      })}
      {out ? (
        <>
          <line x1={x(value)} y1="6" x2={x(value)} y2="26" stroke="#CF3410" strokeWidth="2.5" />
          <line x1={x(value)} y1="26" x2={x(lim)} y2="26" stroke="#CF3410" strokeWidth="2.5" />
          <circle cx={x(value)} cy="6" r="4.5" fill="#CF3410" />
        </>
      ) : (
        <circle
          cx={x(value)}
          cy="14"
          r="4.5"
          fill="#FBF8F2"
          stroke="#16140F"
          strokeWidth="2"
        />
      )}
    </svg>
  );
}
