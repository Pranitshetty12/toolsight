import { animate } from "motion";
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { loadTrace, type Story } from "./data";
import { CHANGE, KEEP, PHOTO, row, UNSURE, type Action } from "./policy";

export const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Pixel width of an element, so charts are drawn at true size and text never shrinks. */
export function useWidth<T extends HTMLElement>(): [(el: T | null) => void, number] {
  const [el, ref] = useState<T | null>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.round(e!.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [ref, w];
}

/** A number that travels to its new value, and is simply there with reduced motion. */
export function useTravel(to: number, ms = 420): number {
  const [v, setV] = useState(to);
  const from = useRef(to);
  useEffect(() => {
    if (from.current === to) return;
    if (still()) {
      from.current = to;
      setV(to);
      return;
    }
    const run = animate(from.current, to, {
      duration: ms / 1000,
      ease: [0.22, 0.8, 0.2, 1],
      onUpdate: (x: number) => {
        from.current = x;
        setV(x);
      },
    });
    return () => run.stop();
  }, [to, ms]);
  return v;
}

export function Label({ action }: { action: Action }) {
  const shape: Record<Action, ReactNode> = {
    [KEEP]: <path d="M3 10h11M10 5l5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2.2" />,
    [PHOTO]: <path d="M10 2l8 8-8 8-8-8z" fill="var(--saw)" />,
    [CHANGE]: <path d="M10 2l9 16H1z" fill="var(--warn)" />,
    [UNSURE]: <path d="M4 10h12" stroke="currentColor" strokeWidth="2.2" strokeDasharray="3 3" />,
  };
  return (
    <span className="label">
      <svg viewBox="0 0 20 20" aria-hidden="true">
        {shape[action]}
      </svg>
      {action}
    </span>
  );
}

export function Hatch({ id, color = "var(--ink)" }: { id: string; color?: string }) {
  return (
    <pattern id={id} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="6" height="6" fill={color} opacity="0.1" />
      <line x1="0" x2="0" y1="0" y2="6" stroke={color} strokeWidth="1.3" opacity="0.55" />
    </pattern>
  );
}

export function Table({ caption, head, rows, open }: { caption: string; head: string[]; rows: (string | number)[][]; open?: boolean }) {
  return (
    <details open={open}>
      <summary className="small">Show the numbers as a table</summary>
      <div className="scroll" tabIndex={0} role="region" aria-label={caption}>
        <table>
          <caption className="small" style={{ textAlign: "left" }}>
            {caption}
          </caption>
          <thead>
            <tr>
              {head.map((h, i) => (
                <th key={h} scope="col" className={i ? "num" : ""}>
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => (
                  <td key={j} className={j ? "num" : ""}>
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

/** Heard, saw and together on one wear scale. The range travels when the photo changes it. */
export function Scale({ s, cut, photoCut, max }: { s: Story; cut: number; photoCut: number; max: number }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const id = useId();
  const i = row(s, cut, photoCut);
  const t = s.states;
  const open = t.reason[i] !== t.reasons.indexOf("");
  const low = useTravel(t.low[i]!);
  const high = useTravel(t.high[i]!);
  const mid = useTravel(t.pred[i]!);
  const heard = s.sensor[cut];
  const saw = photoCut >= 0 ? s.photo[photoCut] : null;
  const left = 4;
  const x = (v: number) => left + (Math.min(v, max) / max) * Math.max(10, w - left - 10);
  const H = 176;
  const step = w && w < 360 ? 200 : 100;
  const ticks = Array.from({ length: Math.floor(max / step) + 1 }, (_, k) => k * step);
  return (
    <div ref={ref} className="chart">
      <svg
        viewBox={`0 0 ${Math.max(w, 10)} ${H}`}
        height={H}
        role="img"
        aria-label={`Sensors say ${heard ?? "nothing"} micrometers. ${saw == null ? "No photo taken." : `The photo says ${saw}.`} Together ${t.pred[i]}, between ${t.low[i]} and ${t.high[i]}. The limit is ${s.limit}.`}
      >
        <defs>
          <Hatch id={id} />
        </defs>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={x(v)} x2={x(v)} y1={142} y2={150} stroke="var(--rule)" />
            <text x={x(v)} y={166} textAnchor={v === 0 ? "start" : v === max ? "end" : "middle"}>
              {v}
              {v === ticks.at(-1) ? " µm" : ""}
            </text>
          </g>
        ))}
        {Array.from({ length: max / 10 + 1 }, (_, k) => (
          <line key={k} x1={x(k * 10)} x2={x(k * 10)} y1={142} y2={k % 5 ? 145 : 148} stroke="var(--rule)" strokeWidth="0.8" />
        ))}
        <line x1={left} x2={w - 10} y1={142} y2={142} stroke="var(--rule)" />
        <line x1={x(s.limit)} x2={x(s.limit)} y1={6} y2={142} stroke="var(--warn)" strokeDasharray="5 4" strokeWidth="1.6" />
        <text x={x(s.limit) + 6} y={16}>
          limit {s.limit}
        </text>
        <text y={32}>heard</text>
        {heard != null && (
          <g>
            <line x1={x(0)} x2={x(heard)} y1={42} y2={42} stroke="var(--heard)" strokeWidth="2" />
            <circle cx={x(heard)} cy={42} r="6" fill="var(--heard)" />
            <text className="strong" x={Math.min(x(heard) + 12, w - 60)} y={47}>
              {heard}
            </text>
          </g>
        )}
        <text y={72}>saw</text>
        {saw != null ? (
          <g>
            <line x1={x(0)} x2={x(saw)} y1={82} y2={82} stroke="var(--saw)" strokeWidth="2" strokeDasharray="7 3" />
            <path d={`M${x(saw)} 74l8 8-8 8-8-8z`} fill="var(--saw)" />
            <text className="strong" x={Math.min(x(saw) + 14, w - 60)} y={87}>
              {saw}
            </text>
          </g>
        ) : (
          <text x={52} y={72}>
            nothing yet
          </text>
        )}
        <text y={112}>together</text>
        <rect x={x(low)} y={118} width={Math.max(2, x(high) - x(low))} height={18} fill={`url(#${id})`} stroke="var(--ink)" strokeWidth={open ? 0 : 1} strokeDasharray={open ? "3 3" : undefined} />
        <line x1={x(mid)} x2={x(mid)} y1={114} y2={140} stroke="var(--ink)" strokeWidth="3" />
      </svg>
    </div>
  );
}

export function Prices({ keep, photo, change, best, taken }: { keep: number; photo: number; change: number; best: Action; taken?: boolean }) {
  const top = Math.max(keep, taken ? 0 : photo, change, 1);
  const rows: [string, number, Action][] = [
    ["keep cutting", keep, KEEP],
    ["take a photo", photo, PHOTO],
    ["change tool", change, CHANGE],
  ];
  return (
    <div className="prices">
      {rows.map(([name, v, a]) => (
        <div key={name} className={`price ${best === a ? "best" : ""}`}>
          <span>{name}</span>
          <span className="track" aria-hidden="true">
            <span className="fill" style={{ width: taken && a === PHOTO ? 0 : `${(v / top) * 100}%`, transition: "width 240ms ease-out" }} />
          </span>
          <output>{taken && a === PHOTO ? "taken" : v.toFixed(1)}</output>
        </div>
      ))}
    </div>
  );
}

/** One mark per cut, longer every tenth, like a steel rule. Drag it, or use the arrow keys. */
export function Ruler({ n, cut, taken, onCut, end, label }: { n: number; cut: number; taken: number[]; onCut: (c: number) => void; end?: number; label: string }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const inner = Math.max(10, w - 36);
  const x = (c: number) => ((c + 0.5) / n) * inner;
  const every = n > inner / 6 ? 2 : 1;
  return (
    <div className="ruler" ref={ref}>
      <input type="range" min={0} max={end ?? n - 1} value={cut} onChange={(e) => onCut(Number(e.target.value))} aria-label={label} aria-valuetext={`cut ${cut} of ${n - 1}`} style={end === undefined ? undefined : { width: `${((end + 1) / n) * inner}px` }} />
      <svg viewBox={`0 0 ${inner} 62`} preserveAspectRatio="none" aria-hidden="true">
        {Array.from({ length: n }, (_, c) =>
          c % every ? null : <line key={c} x1={x(c)} x2={x(c)} y1={0} y2={c % 10 === 0 ? 20 : c % 5 === 0 ? 14 : 8} stroke="var(--ink)" strokeWidth={c % 10 === 0 ? 1.4 : 0.9} opacity={end !== undefined && c > end ? 0.3 : 1} />,
        )}
        {Array.from({ length: Math.ceil(n / 10) }, (_, k) =>
          (k % (inner < 500 ? 2 : 1)) === 0 ? (
            <text key={k} x={x(k * 10)} y={36} textAnchor={k === 0 ? "start" : x(k * 10) > inner - 14 ? "end" : "middle"} fontSize="13" fill="var(--ink-2)">
              {k * 10}
            </text>
          ) : null,
        )}
        {taken.filter((c) => c <= cut).map((c) => (
          <path key={c} d={`M${x(c)} 42l6 6-6 6-6-6z`} fill="var(--saw)" />
        ))}
        <line x1={x(cut)} x2={x(cut)} y1={0} y2={62} stroke="var(--ink)" strokeWidth="2.5" />
        <path d={`M${x(cut) - 7} 62h14l-7-9z`} fill="var(--ink)" />
      </svg>
    </div>
  );
}

/** The recording as minimum and maximum per bucket, so no spike is lost. Drawn only when it changes. */
export function Trace({ s, cut }: { s: Story; cut: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [data, setData] = useState<Int8Array | null>(null);
  const [failed, setFailed] = useState("");
  const [box, w] = useWidth<HTMLDivElement>();
  useEffect(() => {
    if (!s.trace) return;
    let live = true;
    loadTrace(s.tool).then((d) => live && setData(d)).catch((e: Error) => live && setFailed(e.message));
    return () => {
      live = false;
    };
  }, [s]);
  const [theme, setTheme] = useState(0);
  useEffect(() => {
    const mo = new MutationObserver(() => setTheme((v) => v + 1));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const on = () => setTheme((v) => v + 1);
    mq.addEventListener("change", on);
    return () => {
      mo.disconnect();
      mq.removeEventListener("change", on);
    };
  }, []);
  useEffect(() => {
    const el = ref.current;
    if (!el || !data || !w || !s.trace) return;
    const dpr = Math.min(2, devicePixelRatio || 1);
    const H = 96;
    if (el.width !== w * dpr) {
      el.width = w * dpr;
      el.height = H * dpr;
    }
    const g = el.getContext("2d")!;
    const css = getComputedStyle(document.documentElement);
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, H);
    const B = s.trace.buckets;
    const K = s.trace.channels.length;
    const [a, z] = s.trace.region[cut]!;
    g.fillStyle = css.getPropertyValue("--shade");
    if (z > a) {
      g.fillRect(0, 0, a * w, H);
      g.fillRect(z * w, 0, (1 - z) * w, H);
    }
    g.fillStyle = css.getPropertyValue("--heard");
    for (let k = 0; k < K; k++) {
      const mid = H * (k === 0 ? 0.3 : 0.79);
      const amp = H * (k === 0 ? 0.29 : 0.19);
      const base = (cut * K + k) * B * 2;
      for (let b = 0; b < B; b++) {
        const lo = data[base + b * 2]!;
        if (lo === -128) continue;
        const hi = data[base + b * 2 + 1]!;
        const y1 = mid - (hi / 127) * amp;
        const y0 = mid - (lo / 127) * amp;
        g.fillRect((b / B) * w, y1, Math.max(1, w / B - 0.4), Math.max(1, y0 - y1));
      }
    }
  }, [data, cut, w, s, theme]);
  if (!s.trace) return <p className="traces small">The sound of this tool is not in the sample.</p>;
  const empty = data !== null && data[cut * s.trace.channels.length * s.trace.buckets * 2] === -128;
  return (
    <div className="traces" ref={box}>
      <canvas ref={ref} role="img" aria-label={`Sound and cross force during cut ${cut}. Shaded parts are air, not cutting.`} />
      <div className="legend small">
        <span>sound above, cross force below, shaded where the tool was not cutting</span>
        {empty && <span className="warn">this cut has no recording</span>}
        {failed && <span className="warn">{failed}</span>}
        {s.dead[cut] && <span>channels out: {s.dead[cut]!.replaceAll(":", " ").replaceAll(",", ", ")}</span>}
      </div>
    </div>
  );
}

export interface Point {
  cut: number;
  photoCut: number;
}

/** Estimated wear through time, with the range that was known at each cut. */
export function WearChart({ s, cut, path, taken, truth, max }: { s: Story; cut: number; path: Point[]; taken: number[]; truth: boolean; max: number }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const id = useId();
  const [tip, setTip] = useState<{ c: number; px: number; py: number } | null>(null);
  const H = 300;
  const m = { l: 44, r: 14, t: 14, b: 30 };
  const x = (c: number) => m.l + (c / Math.max(1, s.n - 1)) * Math.max(10, w - m.l - m.r);
  const y = (v: number) => H - m.b - (Math.min(v, max) / max) * (H - m.t - m.b);
  const t = s.states;
  const rows = path.filter((p) => p.cut <= cut).map((p) => ({ ...p, i: row(s, p.cut, p.photoCut) }));
  const line = (f: (i: number) => number) => rows.map((p, k) => `${k ? "L" : "M"}${x(p.cut).toFixed(1)} ${y(f(p.i)).toFixed(1)}`).join("");
  const band = rows.length ? `${line((i) => t.high[i]!)}${[...rows].reverse().map((p) => `L${x(p.cut).toFixed(1)} ${y(t.low[p.i]!).toFixed(1)}`).join("")}Z` : "";
  const heard = rows.filter((p) => s.sensor[p.cut] != null).map((p, k) => `${k ? "L" : "M"}${x(p.cut).toFixed(1)} ${y(s.sensor[p.cut]!).toFixed(1)}`).join("");
  const onMove = useCallback(
    (e: React.PointerEvent) => {
      const r = e.currentTarget.getBoundingClientRect();
      const c = Math.round(((e.clientX - r.left - m.l) / Math.max(10, r.width - m.l - m.r)) * (s.n - 1));
      if (c >= 0 && c <= cut) setTip({ c, px: e.clientX, py: e.clientY });
      else setTip(null);
    },
    [cut, s.n, m.l, m.r],
  );
  const hit = tip && rows[tip.c];
  return (
    <div className="chart" ref={ref}>
      <div className="legend">
        <span><svg viewBox="0 0 26 14"><path d="M0 7h26" stroke="var(--ink)" strokeWidth="3" /></svg>estimate</span>
        <span><svg viewBox="0 0 26 14"><rect width="26" height="14" fill={`url(#${id}l)`} /><defs><Hatch id={`${id}l`} /></defs></svg>90% range</span>
        <span><svg viewBox="0 0 26 14"><path d="M0 7h26" stroke="var(--heard)" strokeWidth="1.8" /></svg>sensors</span>
        <span><svg viewBox="0 0 26 14"><path d="M13 0l7 7-7 7-7-7z" fill="var(--saw)" /></svg>photo</span>
        {truth && <span><svg viewBox="0 0 26 14"><circle cx="13" cy="7" r="4" fill="var(--plate)" stroke="var(--ink)" strokeWidth="1.6" /></svg>expert’s measurement</span>}
      </div>
      <svg viewBox={`0 0 ${Math.max(w, 10)} ${H}`} height={H} role="img" aria-label={`Estimated wear of tool ${s.tool} up to cut ${cut}`} onPointerMove={onMove} onPointerLeave={() => setTip(null)}>
        <defs>
          <Hatch id={id} />
        </defs>
        {[0, 100, 200, 300, 400, 500].filter((v) => v <= max).map((v) => (
          <g key={v}>
            <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} stroke="var(--hair)" strokeWidth="0.8" />
            <text x={m.l - 8} y={y(v) + 4} textAnchor="end">{v}</text>
          </g>
        ))}
        {Array.from({ length: Math.floor((s.n - 1) / 20) + 1 }, (_, k) => k * 20).map((c) => (
          <text key={c} x={x(c)} y={H - 8} textAnchor="middle">{c}</text>
        ))}
        <path d={band} fill={`url(#${id})`} />
        <line x1={m.l} x2={w - m.r} y1={y(s.limit)} y2={y(s.limit)} stroke="var(--warn)" strokeWidth="1.6" strokeDasharray="6 4" />
        <text x={w - m.r} y={y(s.limit) - 6} textAnchor="end">limit {s.limit} µm</text>
        <path d={heard} fill="none" stroke="var(--heard)" strokeWidth="1.6" />
        <path d={line((i) => t.pred[i]!)} fill="none" stroke="var(--ink)" strokeWidth="2.6" />
        {taken.filter((c) => c <= cut && s.photo[c] != null).map((c) => (
          <path key={c} d={`M${x(c)} ${y(s.photo[c]!) - 7}l7 7-7 7-7-7z`} fill="var(--saw)" stroke="var(--plate)" strokeWidth="1.5" />
        ))}
        {truth && s.wear.map((v, c) => (v == null ? null : <circle key={c} cx={x(c)} cy={y(v)} r="3" fill="var(--plate)" stroke="var(--ink)" strokeWidth="1.3" />))}
        {truth && s.cross !== null && (
          <g>
            <line x1={x(s.cross)} x2={x(s.cross)} y1={m.t} y2={H - m.b} stroke="var(--warn)" strokeWidth="1.6" />
            <text x={x(s.cross) + (x(s.cross) > w * 0.7 ? -6 : 6)} y={m.t + 10} textAnchor={x(s.cross) > w * 0.7 ? "end" : "start"}>crossed at cut {s.cross}</text>
          </g>
        )}
        <line x1={x(cut)} x2={x(cut)} y1={m.t} y2={H - m.b} stroke="var(--ink)" strokeWidth="1.2" opacity="0.6" />
        {hit && <line x1={x(hit.cut)} x2={x(hit.cut)} y1={m.t} y2={H - m.b} stroke="var(--ink-3)" strokeDasharray="2 3" />}
      </svg>
      {hit && tip && (
        <div className="tip" style={{ left: Math.min(tip.px + 14, innerWidth - 250), top: tip.py + 14 }}>
          Cut {hit.cut}: {t.pred[hit.i]} µm, {t.low[hit.i]}–{t.high[hit.i]}. Sensors {s.sensor[hit.cut] ?? "none"}.
        </div>
      )}
      <Table
        caption={`Tool ${s.tool}, micrometers`}
        head={["cut", "estimate", "low", "high", "sensors", "last photo", ...(truth ? ["expert"] : [])]}
        rows={rows.filter((_, k) => k % 5 === 0 || k === rows.length - 1).map((p) => [p.cut, t.pred[p.i]!, t.low[p.i]!, t.high[p.i]!, s.sensor[p.cut] ?? "none", p.photoCut < 0 ? "none" : `cut ${p.photoCut}`, ...(truth ? [s.wear[p.cut] ?? "none"] : [])])}
      />
    </div>
  );
}

export interface Dot {
  name: string;
  mean: number;
  low: number;
  high: number;
  bold?: boolean;
  bad?: boolean;
}

/** Means with 95% intervals. One scale, sorted by the caller. */
export function Dots({ rows, unit, max, caption, zero }: { rows: Dot[]; unit: string; max?: number; caption: string; zero?: boolean }) {
  const [ref, w] = useWidth<HTMLDivElement>();
  const left = w < 520 ? 118 : 190;
  const top = max ?? Math.max(...rows.map((r) => r.high)) * 1.06;
  const bottom = zero ? Math.min(0, ...rows.map((r) => r.low)) * 1.08 : 0;
  const x = (v: number) => left + ((Math.min(v, top) - bottom) / (top - bottom)) * Math.max(10, w - left - 70);
  const H = rows.length * 34 + 26;
  const step = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200].find((k) => (top - bottom) / k <= (w < 520 ? 4 : 7)) ?? 500;
  const ticks: number[] = [];
  for (let v = Math.ceil(bottom / step) * step; v <= top; v += step) ticks.push(Math.round(v * 100) / 100);
  return (
    <div className="chart" ref={ref}>
      <svg viewBox={`0 0 ${Math.max(w, 10)} ${H}`} height={H} role="img" aria-label={caption}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={x(v)} x2={x(v)} y1={4} y2={H - 22} stroke={v === 0 && zero ? "var(--ink)" : "var(--hair)"} strokeWidth={v === 0 && zero ? 1.4 : 0.8} />
            <text x={x(v)} y={H - 6} textAnchor="middle">{v}</text>
          </g>
        ))}
        {rows.map((r, k) => {
          const cy = 20 + k * 34;
          return (
            <g key={r.name}>
              <text className={r.bold ? "strong" : ""} x={left - 12} y={cy + 4} textAnchor="end">{r.name}</text>
              <line x1={x(r.low)} x2={x(r.high)} y1={cy} y2={cy} stroke="var(--ink)" strokeWidth={r.bold ? 3 : 1.6} />
              <line x1={x(r.low)} x2={x(r.low)} y1={cy - 5} y2={cy + 5} stroke="var(--ink)" strokeWidth="1.4" />
              <line x1={x(r.high)} x2={x(r.high)} y1={cy - 5} y2={cy + 5} stroke="var(--ink)" strokeWidth="1.4" />
              <circle cx={x(r.mean)} cy={cy} r={r.bold ? 6 : 4.5} fill={r.bold ? "var(--ink)" : "var(--plate)"} stroke="var(--ink)" strokeWidth="2" />
              <text className="strong" x={Math.min(x(r.high) + 8, w - 44)} y={cy + 4}>{r.mean}</text>
            </g>
          );
        })}
      </svg>
      <Table caption={`${caption} (${unit}, mean and 95% interval over tools)`} head={["", "mean", "low", "high"]} rows={rows.map((r) => [r.name, r.mean, r.low, r.high])} />
    </div>
  );
}
