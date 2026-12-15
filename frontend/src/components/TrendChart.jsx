import React, { useState } from 'react';

export default function TrendChart({ trendData }) {
  const [hoverIdx, setHoverIdx] = useState(null);

  if (!trendData || !trendData.points || trendData.points.length === 0) {
    return (
      <div className="py-12 text-center font-mono text-[13px] text-ink-3 border-t border-rule">
        No dated test points available for this lab.
      </div>
    );
  }

  const { points, test_name, unit } = trendData;
  const W = 960;
  const Ht = 380;
  const top = 44;
  const bot = 60;
  const left = 28;
  const right = 130;
  const H = Ht - top - bot;

  const refLows = points.map((p) => p.ref_low).filter((v) => v !== null && v !== undefined);
  const refHighs = points.map((p) => p.ref_high).filter((v) => v !== null && v !== undefined);
  const lo = refLows.length > 0 ? Math.min(...refLows) : null;
  const hi = refHighs.length > 0 ? Math.max(...refHighs) : null;

  const vals = points.map((p) => Number(p.value));
  const dmin = Math.min(...vals, lo ?? Infinity);
  const dmax = Math.max(...vals, hi ?? -Infinity);
  const span = dmax - dmin || Math.max(Math.abs(dmax) * 0.2, 1);
  const pad = span * 0.2;

  const y = (v) => top + ((dmax + pad - v) / (dmax - dmin + 2 * pad)) * H;
  const n = points.length;
  const pw = W - left - right;
  const x = (i) => (n === 1 ? left + pw / 2 : left + 44 + (i * (pw - 88)) / (n - 1));

  const bandTop = hi != null ? y(hi) : top;
  const bandBot = lo != null ? y(lo) : top + H;
  const path = points
    .map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p.value).toFixed(1)}`)
    .join(' ');

  const shortDate = (iso) => {
    if (!iso) return '—';
    const parts = iso.split('-');
    if (parts.length !== 3) return iso;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return `${parts[2]} ${months[Number(parts[1]) - 1] || parts[1]}`;
  };

  const activePt = hoverIdx !== null ? points[hoverIdx] : null;
  const activeCx = hoverIdx !== null ? x(hoverIdx) : 0;
  const activeCy = activePt ? y(activePt.value) : 0;
  const activeOut = activePt
    ? (activePt.ref_low != null && activePt.value < activePt.ref_low) ||
      (activePt.ref_high != null && activePt.value > activePt.ref_high)
    : false;

  return (
    <div className="relative js-plotly-plot" data-testid="trend-chart">
      <svg
        viewBox={`0 0 ${W} ${Ht}`}
        className="w-full h-auto overflow-visible"
        role="group"
        aria-label={`${test_name} trend with reference range`}
      >
        {(lo != null || hi != null) && (
          <>
            <rect
              x={left}
              y={bandTop}
              width={W - left - right + 14}
              height={Math.max(2, bandBot - bandTop)}
              fill="#D5E8E0"
              fillOpacity=".85"
            />
            {hi != null && (
              <>
                <line
                  x1={left}
                  y1={bandTop}
                  x2={W - right + 14}
                  y2={bandTop}
                  stroke="#0F6B5C"
                  strokeWidth="1"
                  strokeDasharray="2 4"
                />
                <text
                  x={W - right + 24}
                  y={bandTop + 5}
                  fontFamily="JetBrains Mono, monospace"
                  fontSize="13"
                  fill="#0F6B5C"
                  fontWeight="500"
                >
                  {hi}
                </text>
              </>
            )}
            {lo != null && (
              <>
                <line
                  x1={left}
                  y1={bandBot}
                  x2={W - right + 14}
                  y2={bandBot}
                  stroke="#0F6B5C"
                  strokeWidth="1"
                  strokeDasharray="2 4"
                />
                <text
                  x={W - right + 24}
                  y={bandBot + 5}
                  fontFamily="JetBrains Mono, monospace"
                  fontSize="13"
                  fill="#0F6B5C"
                  fontWeight="500"
                >
                  {lo}
                </text>
              </>
            )}
            <text
              x={W - right + 24}
              y={(bandTop + bandBot) / 2 + 5}
              fontFamily="JetBrains Mono, monospace"
              fontSize="11"
              letterSpacing="1.5"
              fill="#0F6B5C"
            >
              REF {(unit || '').toUpperCase().slice(0, 8)}
            </text>
          </>
        )}

        <line
          x1={left}
          y1={top + H + 10}
          x2={W - right + 14}
          y2={top + H + 10}
          stroke="#16140F"
          strokeWidth="1"
        />

        {points.length > 1 && (
          <path
            className="draw"
            d={path}
            pathLength="1"
            fill="none"
            stroke="#16140F"
            strokeWidth="3"
            strokeLinejoin="miter"
          />
        )}

        {points.map((p, i) => {
          const pLo = p.ref_low ?? lo;
          const pHi = p.ref_high ?? hi;
          const outLow = pLo != null && p.value < pLo;
          const outHigh = pHi != null && p.value > pHi;
          const out = outLow || outHigh;
          const cx = x(i);
          const cy = y(p.value);
          const dir = outHigh ? 'H' : 'L';
          const limY = outHigh ? y(pHi) : outLow ? y(pLo) : cy;
          const labelY = out ? (outHigh ? cy - 16 : cy + 28) : cy - 16;

          return (
            <g key={p.item_id || `${p.date}-${i}`} className="pt" style={{ '--k': i }}>
              {out ? (
                <>
                  <line
                    className="stem"
                    x1={cx}
                    y1={cy}
                    x2={cx}
                    y2={limY}
                    stroke="#CF3410"
                    strokeWidth="3"
                    style={{ '--k': i }}
                  />
                  <circle cx={cx} cy={cy} r="7" fill="#CF3410" />
                </>
              ) : (
                <circle
                  cx={cx}
                  cy={cy}
                  r="6.5"
                  fill="#FBF8F2"
                  stroke="#16140F"
                  strokeWidth="2.5"
                />
              )}

              <text
                x={cx}
                y={labelY}
                textAnchor="middle"
                fontFamily="JetBrains Mono, monospace"
                fontSize="15"
                fontWeight="600"
                fill={out ? '#B82D0B' : '#4A453B'}
              >
                {p.value}
                {out ? ` ${dir}` : ''}
              </text>

              <text
                x={cx}
                y={top + H + 30}
                textAnchor="middle"
                fontFamily="JetBrains Mono, monospace"
                fontSize="12"
                fill="#6F6858"
              >
                {shortDate(p.date)}
              </text>
              <text
                x={cx}
                y={top + H + 46}
                textAnchor="middle"
                fontFamily="JetBrains Mono, monospace"
                fontSize="11"
                fill="#6F6858"
                fillOpacity=".8"
              >
                {(p.date || '').slice(0, 4)}
              </text>

              <circle
                cx={cx}
                cy={cy}
                r="22"
                fill="transparent"
                tabIndex={0}
                role="img"
                aria-label={`${test_name} ${p.value} ${unit || ''} on ${p.date}`}
                onMouseEnter={() => setHoverIdx(i)}
                onMouseLeave={() => setHoverIdx(null)}
                onFocus={() => setHoverIdx(i)}
                onBlur={() => setHoverIdx(null)}
                className="cursor-pointer outline-none"
              />
            </g>
          );
        })}
      </svg>

      {activePt && (
        <div
          className="absolute z-10 pointer-events-none bg-ink text-paper px-3 py-2 shadow-hardsm min-w-[165px]"
          style={{
            left: `${Math.min(80, Math.max(2, (activeCx / W) * 100 - 8))}%`,
            top: `${Math.max(0, (activeCy / Ht) * 100 - 22)}%`,
          }}
        >
          <p className="font-mono text-[11px] uppercase tracking-[.12em] text-paper/60">
            {activePt.date}
          </p>
          <p className={`font-serif text-[32px] leading-none mt-1 tnum ${activeOut ? 'text-[#FF8A66]' : ''}`}>
            {activePt.value}{' '}
            <span className="font-mono text-[12px] text-paper/70">{unit}</span>
          </p>
          {(activePt.ref_low != null || activePt.ref_high != null) && (
            <p className="font-mono text-[11px] text-paper/70 mt-1">
              Ref: {activePt.ref_low ?? '—'} – {activePt.ref_high ?? '—'}
            </p>
          )}
        </div>
      )}

      <p className="font-mono text-[12px] text-ink-3 mt-3 flex flex-wrap items-center gap-4">
        <span className="flex items-center gap-1.5">
          <i className="w-3 h-3 rounded-full bg-signal block" />
          outside range, stem to limit
        </span>
        <span className="flex items-center gap-1.5">
          <i className="w-3 h-3 rounded-full border-2 border-ink block" />
          within range
        </span>
        <span>hover or focus point for details</span>
      </p>
    </div>
  );
}
