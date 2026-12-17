import React, { useEffect, useRef, useState } from 'react';

const COLORS = { base: '#c8321e', active: '#1a1a1a' };

const clamp01 = (v) => Math.min(1, Math.max(0, v));

function Shape({ a, w, h, active }) {
  const color = active ? COLORS.active : COLORS.base;
  const x1 = a.x1 * w;
  const y1 = a.y1 * h;
  const x2 = a.x2 * w;
  const y2 = a.y2 * h;
  const common = { fill: active ? 'rgba(26,26,26,0.12)' : 'rgba(200,50,30,0.10)', stroke: color, strokeWidth: active ? 3 : 2 };
  if (a.type === 'rect') {
    return <rect x={Math.min(x1, x2)} y={Math.min(y1, y2)} width={Math.abs(x2 - x1)} height={Math.abs(y2 - y1)} {...common} />;
  }
  if (a.type === 'ellipse') {
    return (
      <ellipse cx={(x1 + x2) / 2} cy={(y1 + y2) / 2} rx={Math.abs(x2 - x1) / 2} ry={Math.abs(y2 - y1) / 2} {...common} />
    );
  }
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const head = 14;
  const p = (d) => `${x2 - head * Math.cos(ang + d)},${y2 - head * Math.sin(ang + d)}`;
  return (
    <g stroke={color} strokeWidth={common.strokeWidth} fill="none" strokeLinecap="round">
      <line x1={x1} y1={y1} x2={x2} y2={y2} />
      <polyline points={`${p(0.45)} ${x2},${y2} ${p(-0.45)}`} />
    </g>
  );
}

/**
 * Image with an SVG annotation overlay. Annotation coordinates are normalised (0..1)
 * so they survive any display size. Pass `tool` ('rect'|'ellipse'|'arrow') to draw.
 */
export default function AnnotatedImage({
  src,
  annotations,
  tool = null,
  selectedId = null,
  onSelect,
  onDraw,
}) {
  const imgRef = useRef(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [draft, setDraft] = useState(null);

  useEffect(() => {
    const el = imgRef.current;
    if (!el) return undefined;
    const measure = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    measure();
    return () => ro.disconnect();
  }, [src]);

  const point = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: clamp01((e.clientX - r.left) / r.width), y: clamp01((e.clientY - r.top) / r.height) };
  };

  const onDown = (e) => {
    if (!tool) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const { x, y } = point(e);
    setDraft({ type: tool, x1: x, y1: y, x2: x, y2: y });
  };
  const onMove = (e) => {
    if (!draft) return;
    const { x, y } = point(e);
    setDraft({ ...draft, x2: x, y2: y });
  };
  const onUp = () => {
    if (!draft) return;
    const big = Math.hypot(draft.x2 - draft.x1, draft.y2 - draft.y1) > 0.02;
    if (big) onDraw?.({ ...draft, id: crypto.randomUUID(), label: '' });
    setDraft(null);
  };

  return (
    <div className="relative inline-block max-w-full border-2 border-ink bg-ink select-none">
      <img
        ref={imgRef}
        src={src}
        alt="Medical scan"
        draggable={false}
        onLoad={(e) => setSize({ w: e.currentTarget.clientWidth, h: e.currentTarget.clientHeight })}
        className="block max-w-full max-h-[70vh]"
      />
      {size.w > 0 && (
        <svg
          width={size.w}
          height={size.h}
          className="absolute inset-0"
          style={{ cursor: tool ? 'crosshair' : 'default', touchAction: 'none' }}
          onPointerDown={onDown}
          onPointerMove={onMove}
          onPointerUp={onUp}
        >
          {annotations.map((a, i) => {
            const active = a.id === selectedId;
            const bx = Math.min(a.x1, a.x2) * size.w;
            const by = Math.min(a.y1, a.y2) * size.h;
            return (
              <g key={a.id} onClick={() => onSelect?.(a.id)} style={{ cursor: 'pointer' }}>
                <Shape a={a} w={size.w} h={size.h} active={active} />
                <circle cx={bx} cy={by} r={11} fill={active ? COLORS.active : COLORS.base} />
                <text x={bx} y={by + 4} textAnchor="middle" fontSize="12" fontWeight="700" fill="#fff">
                  {i + 1}
                </text>
              </g>
            );
          })}
          {draft && <Shape a={draft} w={size.w} h={size.h} active />}
        </svg>
      )}
    </div>
  );
}
