// Lightweight SVG charts (no chart library). Colors come from CSS variables (--viz-1..4 and the
// app's status tones), so every chart follows the light/dark theme toggle.
// Conventions: thin marks, 4px rounded data-ends, 2px surface gaps between stacked segments,
// hover tooltip on every chart, legend with values for >= 2 series, optional table view.
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../Icon';

export const SERIES = ['var(--viz-1)', 'var(--viz-2)', 'var(--viz-3)', 'var(--viz-4)'];

function useWidth(fallback = 600) {
  const ref = useRef(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    if (!ref.current) return undefined;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(120, entry.contentRect.width)));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

function niceMax(value) {
  if (value <= 4) return 4;
  const pow = 10 ** Math.floor(Math.log10(value));
  const n = value / pow;
  const step = n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10;
  return step * pow;
}

const fmt = (n) => (typeof n === 'number' ? n.toLocaleString() : n);

function Tooltip({ x, y, title, rows }) {
  return (
    <div className="chart-tooltip" style={{ left: x, top: y }} role="status">
      {title && <div className="tt-title">{title}</div>}
      {rows.map((r) => (
        <div className="tt-row" key={r.label}>
          <span className="legend-item">
            {r.color && <span className="swatch" style={{ background: r.color }} />}
            {r.label}
          </span>
          <strong>{fmt(r.value)}</strong>
        </div>
      ))}
    </div>
  );
}

export function Legend({ items }) {
  return (
    <div className="legend">
      {items.map((i) => (
        <span className="legend-item" key={i.label}>
          <span className="swatch" style={{ background: i.color }} />
          {i.label}
          {i.value !== undefined && <strong>{fmt(i.value)}</strong>}
        </span>
      ))}
    </div>
  );
}

function TableToggle({ open, onToggle }) {
  return (
    <div className="chart-toolbar">
      <button type="button" className="btn btn-ghost btn-xs" onClick={onToggle} aria-pressed={open}>
        <Icon name={open ? 'barChart' : 'table'} size={13} /> {open ? 'Chart' : 'Table'}
      </button>
    </div>
  );
}

function DataTable({ data, xKey, formatX, series }) {
  return (
    <div className="table-scroll">
      <table className="chart-table">
        <thead>
          <tr>
            <th>Period</th>
            {series.map((s) => (
              <th key={s.key}>{s.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((d) => (
            <tr key={d[xKey]}>
              <td>{formatX(d[xKey])}</td>
              {series.map((s) => (
                <td key={s.key}>{fmt(d[s.key])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const PAD = { top: 12, right: 12, bottom: 26, left: 34 };

function YGrid({ max, innerW, innerH }) {
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => Math.round(max * t));
  return ticks.map((t) => {
    const y = PAD.top + innerH - (t / max) * innerH;
    return (
      <g key={t}>
        <line className={t === 0 ? 'axis-line' : 'grid-line'} x1={PAD.left} x2={PAD.left + innerW} y1={y} y2={y} />
        <text x={PAD.left - 6} y={y + 3} textAnchor="end">
          {fmt(t)}
        </text>
      </g>
    );
  });
}

/** Line/area chart for change over time. One y-axis only. */
export function AreaChart({ data, xKey, series, height = 220, formatX = (v) => v, area = true }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const [table, setTable] = useState(false);
  const innerW = width - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const max = niceMax(Math.max(1, ...data.flatMap((d) => series.map((s) => d[s.key] || 0))));
  const step = data.length > 1 ? innerW / (data.length - 1) : innerW;
  const xAt = (i) => PAD.left + i * step;
  const yAt = (v) => PAD.top + innerH - (v / max) * innerH;
  const labelEvery = Math.max(1, Math.ceil(data.length / Math.max(2, Math.floor(innerW / 70))));

  const onMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const i = Math.round((e.clientX - rect.left - PAD.left) / step);
    setHover(Math.max(0, Math.min(data.length - 1, i)));
  };

  return (
    <div className="chart" ref={ref}>
      <TableToggle open={table} onToggle={() => setTable((t) => !t)} />
      {table ? (
        <DataTable data={data} xKey={xKey} formatX={formatX} series={series} />
      ) : (
        <>
          <svg height={height} onMouseMove={onMove} onMouseLeave={() => setHover(null)} role="img">
            <YGrid max={max} innerW={innerW} innerH={innerH} />
            {data.map((d, i) =>
              i % labelEvery === 0 || i === data.length - 1 ? (
                <text key={d[xKey]} x={xAt(i)} y={height - 8} textAnchor="middle">
                  {formatX(d[xKey])}
                </text>
              ) : null,
            )}
            {series.map((s, si) => {
              const color = s.color || SERIES[si];
              const points = data.map((d, i) => `${xAt(i)},${yAt(d[s.key] || 0)}`).join(' ');
              return (
                <g key={s.key}>
                  {area && series.length === 1 && (
                    <polygon
                      points={`${xAt(0)},${yAt(0)} ${points} ${xAt(data.length - 1)},${yAt(0)}`}
                      fill={color}
                      opacity="0.12"
                    />
                  )}
                  <polyline points={points} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
                </g>
              );
            })}
            {hover !== null && (
              <g>
                <line className="crosshair" x1={xAt(hover)} x2={xAt(hover)} y1={PAD.top} y2={PAD.top + innerH} />
                {series.map((s, si) => (
                  <circle
                    key={s.key}
                    cx={xAt(hover)}
                    cy={yAt(data[hover][s.key] || 0)}
                    r="4.5"
                    fill={s.color || SERIES[si]}
                    stroke="var(--surface)"
                    strokeWidth="2"
                  />
                ))}
              </g>
            )}
          </svg>
          {hover !== null && (
            <Tooltip
              x={xAt(hover)}
              y={yAt(Math.max(...series.map((s) => data[hover][s.key] || 0)))}
              title={formatX(data[hover][xKey])}
              rows={series.map((s, si) => ({ label: s.label, value: data[hover][s.key], color: s.color || SERIES[si] }))}
            />
          )}
          {series.length > 1 && (
            <Legend items={series.map((s, si) => ({ label: s.label, color: s.color || SERIES[si] }))} />
          )}
        </>
      )}
    </div>
  );
}

/** Stacked vertical bars (composition per period). */
export function StackedBarChart({ data, xKey, series, height = 220, formatX = (v) => v }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const [table, setTable] = useState(false);
  const innerW = width - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const totals = data.map((d) => series.reduce((sum, s) => sum + (d[s.key] || 0), 0));
  const max = niceMax(Math.max(1, ...totals));
  const band = innerW / Math.max(1, data.length);
  const barW = Math.min(36, band * 0.6);
  const GAP = 2;
  const seriesTotals = series.map((s) => data.reduce((sum, d) => sum + (d[s.key] || 0), 0));

  return (
    <div className="chart" ref={ref}>
      <TableToggle open={table} onToggle={() => setTable((t) => !t)} />
      {table ? (
        <DataTable data={data} xKey={xKey} formatX={formatX} series={series} />
      ) : (
        <>
          <svg height={height} onMouseLeave={() => setHover(null)} role="img">
            <YGrid max={max} innerW={innerW} innerH={innerH} />
            {data.map((d, i) => {
              const x = PAD.left + band * i + (band - barW) / 2;
              let y = PAD.top + innerH;
              const segments = series
                .map((s, si) => ({ value: d[s.key] || 0, color: s.color || SERIES[si] }))
                .filter((s) => s.value > 0);
              return (
                <g key={d[xKey]} onMouseEnter={() => setHover(i)}>
                  {/* hit target bigger than the mark */}
                  <rect x={PAD.left + band * i} y={PAD.top} width={band} height={innerH} fill="transparent" />
                  {segments.map((s, k) => {
                    const h = (s.value / max) * innerH;
                    const isTop = k === segments.length - 1;
                    const segH = Math.max(0, h - (isTop ? 0 : GAP));
                    y -= h;
                    const top = y + (isTop ? 0 : GAP);
                    const r = isTop ? Math.min(4, segH, barW / 2) : 0;
                    const path = `M${x},${top + segH} V${top + r} Q${x},${top} ${x + r},${top} H${x + barW - r} Q${x + barW},${top} ${x + barW},${top + r} V${top + segH} Z`;
                    return <path key={k} d={path} fill={s.color} opacity={hover === null || hover === i ? 1 : 0.55} />;
                  })}
                  <text x={x + barW / 2} y={height - 8} textAnchor="middle">
                    {formatX(d[xKey])}
                  </text>
                </g>
              );
            })}
          </svg>
          {hover !== null && (
            <Tooltip
              x={PAD.left + band * hover + band / 2}
              y={PAD.top + innerH - (totals[hover] / max) * innerH}
              title={`${formatX(data[hover][xKey])} · ${fmt(totals[hover])} total`}
              rows={series.map((s, si) => ({ label: s.label, value: data[hover][s.key] || 0, color: s.color || SERIES[si] }))}
            />
          )}
          <Legend items={series.map((s, si) => ({ label: s.label, color: s.color || SERIES[si], value: seriesTotals[si] }))} />
        </>
      )}
    </div>
  );
}

/** Donut for part-to-whole of a few states. Center shows the total. */
export function Donut({ items, size = 168, thickness = 22, centerLabel = 'total' }) {
  const [hover, setHover] = useState(null);
  const total = items.reduce((s, i) => s + i.value, 0);
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  const visible = items.filter((i) => i.value > 0);
  const gapLen = visible.length > 1 ? 2 : 0;
  let offset = 0;
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="chart" style={{ width: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" onMouseLeave={() => setHover(null)}>
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--viz-track)" strokeWidth={thickness} />
          {visible.map((item) => {
            const len = total ? (item.value / total) * c : 0;
            const dash = `${Math.max(0, len - gapLen)} ${c}`;
            const el = (
              <circle
                key={item.label}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                stroke={item.color}
                strokeWidth={hover === item.label ? thickness + 4 : thickness}
                strokeDasharray={dash}
                strokeDashoffset={-offset}
                transform={`rotate(-90 ${size / 2} ${size / 2})`}
                onMouseEnter={() => setHover(item.label)}
                style={{ cursor: 'default', transition: 'stroke-width 120ms' }}
              />
            );
            offset += len;
            return el;
          })}
        </svg>
        <div className="gauge-center" style={{ pointerEvents: 'none' }}>
          {hover ? (
            <>
              <span className="gauge-value">{fmt(items.find((i) => i.label === hover)?.value)}</span>
              <span className="gauge-label">{hover}</span>
            </>
          ) : (
            <>
              <span className="gauge-value">{fmt(total)}</span>
              <span className="gauge-label">{centerLabel}</span>
            </>
          )}
        </div>
      </div>
      <ul className="m-0 flex min-w-[160px] flex-1 list-none flex-col gap-2 p-0 text-[13px]">
        {items.map((item) => (
          <li
            key={item.label}
            className="flex items-center justify-between gap-3"
            onMouseEnter={() => setHover(item.label)}
            onMouseLeave={() => setHover(null)}
          >
            <span className="legend-item text-[var(--text-2)]">
              <span className="swatch" style={{ background: item.color }} />
              {item.icon && <Icon name={item.icon} size={12} />}
              {item.to ? <Link to={item.to}>{item.label}</Link> : item.label}
            </span>
            <span className="text-[var(--text-3)]">
              <strong className="text-[var(--text)]">{fmt(item.value)}</strong>{' '}
              {total ? `${Math.round((item.value / total) * 100)}%` : '0%'}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Ring gauge for a 0-100 score; tone uses status colors (paired with a grade label, never color alone). */
export function Gauge({ value, label, size = 140, thickness = 12 }) {
  const v = Math.max(0, Math.min(100, value ?? 0));
  const tone = v >= 80 ? 'var(--success)' : v >= 50 ? 'var(--warning)' : 'var(--danger)';
  const r = (size - thickness) / 2;
  const c = 2 * Math.PI * r;
  return (
    <div className="gauge" style={{ width: size, height: size }} title={`${v} / 100`}>
      <svg width={size} height={size} role="img" aria-label={`Score ${v} out of 100`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--viz-track)" strokeWidth={thickness} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={tone}
          strokeWidth={thickness}
          strokeLinecap="round"
          strokeDasharray={`${(v / 100) * c} ${c}`}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          style={{ transition: 'stroke-dasharray 600ms var(--ease-out)' }}
        />
      </svg>
      <div className="gauge-center">
        <span className="gauge-value">{value ?? '—'}</span>
        <span className="gauge-label">{label}</span>
      </div>
    </div>
  );
}

/** Tiny trend line; hover shows the exact point. */
export function Sparkline({ values, labels = [], width = 120, height = 32, color = 'var(--viz-1)' }) {
  const [hover, setHover] = useState(null);
  const max = Math.max(1, ...values);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const y = (v) => height - 3 - (v / max) * (height - 6);
  const points = values.map((v, i) => `${i * step},${y(v)}`).join(' ');
  return (
    <div className="chart" style={{ width }}>
      <svg
        width={width}
        height={height}
        onMouseMove={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          setHover(Math.max(0, Math.min(values.length - 1, Math.round((e.clientX - rect.left) / step))));
        }}
        onMouseLeave={() => setHover(null)}
      >
        <polyline points={points} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
        {hover !== null && <circle cx={hover * step} cy={y(values[hover])} r="3.5" fill={color} />}
      </svg>
      {hover !== null && (
        <Tooltip x={hover * step} y={y(values[hover])} title={labels[hover]} rows={[{ label: 'Value', value: values[hover] }]} />
      )}
    </div>
  );
}

/** Ranked horizontal bars (magnitude by item). Values are always printed. */
export function HBarList({ items, color = 'var(--viz-1)', empty = 'No data yet' }) {
  const max = useMemo(() => Math.max(1, ...items.map((i) => i.value)), [items]);
  if (!items.length) return <p className="muted-text text-sm">{empty}</p>;
  return (
    <ul className="hbar-list">
      {items.map((item) => (
        <li key={item.key ?? item.label} className="hbar-row" title={`${item.label}: ${fmt(item.value)}`}>
          {item.to ? (
            <Link to={item.to}>{item.label}</Link>
          ) : (
            <span className="hbar-label">{item.label}</span>
          )}
          <span className="hbar-value">
            {fmt(item.value)}
            {item.hint && <span className="ml-1 font-normal text-[var(--text-3)]">{item.hint}</span>}
          </span>
          <span className="hbar-track">
            <span className="hbar-fill" style={{ width: `${(item.value / max) * 100}%`, background: item.color || color }} />
          </span>
        </li>
      ))}
    </ul>
  );
}

export const shortDate = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
