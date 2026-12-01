import { animate } from "motion";
import { useEffect, useMemo, useRef, useState } from "react";
import { Label, Prices, Ruler, Scale, still, Trace, WearChart, type Point } from "./charts";
import { photoUrl, preload, type Costs, type Index, type Story } from "./data";
import { answers, decide, lastPhoto, prices, replay, row, sentence, PHOTO } from "./policy";

export const MAX_WEAR = (s: Story) => Math.ceil(Math.max(400, ...s.states.high, ...s.wear.map((v) => v ?? 0)) / 100) * 100;
export const scaleMax = (s: Story) => Math.min(600, MAX_WEAR(s));

/** A six-sided iris. `open` runs from 0 (shut) to 1. */
function iris(open: number): string {
  const r = open * 95; // 92 is enough to clear the corners
  const turn = (1 - open) * 1.1;
  return `polygon(${Array.from({ length: 6 }, (_, k) => {
    const a = (k / 6) * Math.PI * 2 + turn;
    return `${50 + r * Math.cos(a) * 0.8}% ${50 + r * Math.sin(a)}%`;
  }).join(",")})`;
}

export function Photo({ s, photoCut, cut, shutter }: { s: Story; photoCut: number; cut: number; shutter: number }) {
  const ref = useRef<HTMLImageElement>(null);
  const played = useRef(shutter);
  useEffect(() => {
    const el = ref.current;
    if (!el || shutter === played.current) return;
    played.current = shutter;
    if (still()) return;
    el.style.clipPath = iris(0);
    const run = animate(0, 1, {
      duration: 0.95,
      ease: [0.5, 0.05, 0.3, 1],
      onUpdate: (v: number) => {
        el.style.clipPath = v >= 1 ? "none" : iris(v);
      },
      onComplete: () => {
        el.style.clipPath = "none";
      },
    });
    return () => {
      run.stop();
      el.style.clipPath = "none";
    };
  }, [shutter]);
  const age = cut - photoCut;
  if (photoCut < 0)
    return (
      <div className="photo">
        <div className="void">
          <b>No photo taken yet</b>
          <span className="small" style={{ color: "#c4bfb5" }}>The camera can only look when the machine stops.</span>
        </div>
      </div>
    );
  return (
    <div className="photo">
      {s.photosShipped ? (
        <img ref={ref} src={photoUrl(s.tool, photoCut)} alt={`Cutting edge of tool ${s.tool} after cut ${photoCut}. The expert’s reading is ${s.wear[photoCut] ?? "missing"} micrometers.`} />
      ) : (
        <div className="void">
          <b>This photo is not in the sample</b>
          <span className="small" style={{ color: "#c4bfb5" }}>Its numbers are. The full data set is linked under Data.</span>
        </div>
      )}
      <span className="tag">
        photo after cut {photoCut}
        {age === 0 ? ", just taken" : `, ${age} cut${age === 1 ? "" : "s"} old`}
      </span>
    </div>
  );
}

export function pathTo(s: Story, taken: number[], cut: number): Point[] {
  return Array.from({ length: cut + 1 }, (_, c) => ({ cut: c, photoCut: lastPhoto(s, taken, c) }));
}

/** Three sentences an operator could act on, and the evidence under them. */
export function Answers({ s, cut, photoCut, costs, index }: { s: Story; cut: number; photoCut: number; costs: Costs; index?: Index }) {
  const i = row(s, cut, photoCut);
  const action = decide(s, i, costs, photoCut !== cut, s.caution);
  const a = answers(s, cut, photoCut, action);
  const kind = photoCut < 0 ? "no photo" : cut - photoCut <= 2 ? "fresh photo" : "older photo";
  const tr = index?.trust?.[kind];
  const fin = index?.trustFinal?.[kind];
  return (
    <dl className="qa">
      <dt>Now</dt>
      <dd>{a.now}</dd>
      <dt>Next</dt>
      <dd>{a.next}</dd>
      <dt>Look</dt>
      <dd>{a.look}</dd>
      <dt>Why</dt>
      <dd>{a.why}</dd>
      <dt>Trust</dt>
      <dd>
        {tr ? `With ${kind === "no photo" ? "no photo" : `${kind === "older photo" ? "an" : "a"} ${kind}`}, the range held the expert’s reading ${Math.round(tr.inside * 100)}% of the time, over ${tr.photos} readings on ${tr.tools} tools held out in turn.${fin ? ` On the ${fin.tools} tools opened only at the end it was ${Math.round(fin.inside * 100)}%, so treat the range as too narrow on a new tool.` : ""}` : "Not measured yet."}
      </dd>
    </dl>
  );
}

export function useTool(s: Story, costs: Costs, start?: number) {
  const run = useMemo(() => replay(s, costs), [s, costs]);
  const own = useMemo(() => run.log.filter(([, a]) => a === PHOTO).map(([c]) => c), [run]);
  const [cut, setCut] = useState(() => start ?? Math.min(run.changeAt ?? s.n - 1, Math.floor((s.n * 2) / 3)));
  const [manual, setManual] = useState<number[] | null>(null);
  const [shutter, setShutter] = useState(0);
  const taken = manual ?? own;
  const photoCut = lastPhoto(s, taken, cut);
  const go = (c: number) => {
    setCut(c);
    preload(s, [c + 1, c + 2, c - 1, ...taken.filter((t) => Math.abs(t - c) < 14)]);
  };
  const take = () => {
    setManual([...taken.filter((c) => c < cut), cut]);
    setShutter((v) => v + 1);
  };
  useEffect(() => preload(s, [cut, photoCut]), [s, cut, photoCut]);
  return { run, cut, go, taken, manual, setManual, photoCut, take, shutter };
}

/** A person says what they measured, or whether the advice was right. */
function Review({ tool, cut }: { tool: number; cut: number }) {
  const [wear, setWear] = useState("");
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (verdict: "right" | "wrong" | null) => {
    setBusy(true);
    setSaid("");
    try {
      const r = await fetch("/api/reviews", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ request_id: crypto.randomUUID(), tool, cut, verdict, wear_um: wear === "" ? null : Number(wear) }),
      });
      if (r.ok) setSaid(`Recorded for tool ${tool}, cut ${cut}.`);
      else if (r.status === 404 || r.status >= 500) setSaid("Reviews need the database. Start the app with docker compose up.");
      else setSaid("That was not recorded. Wear must be between 0 and 5000 µm.");
    } catch {
      setSaid("The server did not answer, so nothing was recorded.");
    }
    setBusy(false);
  };
  return (
    <form className="actions" style={{ alignItems: "end" }} onSubmit={(e) => { e.preventDefault(); if (wear !== "") void send(null); }}>
      <button type="button" className="btn" disabled={busy} onClick={() => void send("right")}>The advice was right</button>
      <button type="button" className="btn" disabled={busy} onClick={() => void send("wrong")}>It was wrong</button>
      <label className="small" style={{ display: "grid", gap: 4 }}>
        Wear you measured, µm
        <input className="btn" style={{ width: 150 }} type="number" min={0} max={4999} value={wear} onChange={(e) => setWear(e.target.value)} />
      </label>
      <button className="btn" disabled={busy || wear === ""}>Record it</button>
      <span className="small" role="status">{said}</span>
    </form>
  );
}

export function Bench({ s, costs, start, index }: { s: Story; costs: Costs; start?: number; index?: Index }) {
  const { run, cut, go, taken, manual, setManual, photoCut, take, shutter } = useTool(s, costs, start);
  const [truth, setTruth] = useState(false);
  const i = row(s, cut, photoCut);
  const action = decide(s, i, costs, photoCut !== cut, s.caution);
  const p = prices(s, i, costs, s.caution);
  const text = sentence(s, cut, photoCut, action);
  const max = scaleMax(s);
  const path = useMemo(() => pathTo(s, taken, cut), [s, taken, cut]);
  const bad = s.photoState[cut] !== "ok";
  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "grid", gap: 10 }}>
        <Label action={action} />
        <p className="lead wide" aria-live="polite">
          {text}
        </p>
      </div>
      <div className="bench">
        <div className="top">
          <Photo s={s} photoCut={photoCut} cut={cut} shutter={shutter} />
          <div className="side">
            <h3>What they mean together</h3>
            <Scale s={s} cut={cut} photoCut={photoCut} max={max} />
            <h3>What each choice is expected to cost</h3>
            <Prices {...p} best={action} taken={photoCut === cut} />
            <p className="small">
              Priced with your costs{s.caution > 1 ? `, worn cuts feared ${s.caution} times over (chosen on training tools)` : ""}. Costs are assumptions.
            </p>
          </div>
        </div>
        <Ruler n={s.n} cut={cut} taken={taken} onCut={go} label={`Cut of tool ${s.tool}`} />
        <Trace s={s} cut={cut} />
      </div>
      <div className="actions">
        <button className="btn main" onClick={take} disabled={bad || photoCut === cut}>
          Take a photo after cut {cut}
        </button>
        <button className="btn" onClick={() => setManual([])} disabled={taken.filter((c) => c <= cut).length === 0}>
          Hide the photos
        </button>
        {manual && (
          <button className="btn" onClick={() => setManual(null)}>
            Use the policy’s photos
          </button>
        )}
        <button className="btn" aria-pressed={truth} onClick={() => setTruth((v) => !v)}>
          {truth ? "Hide" : "Show"} what really happened
        </button>
      </div>
      {bad && <p className="small">{s.photoState[cut] === "none" ? "No photo was taken after this cut." : `The photo of this cut is not usable: ${s.photoState[cut]}.`}</p>}
      {run.changeAt !== null && cut > run.changeAt && (
        <p className="small">The policy changed this tool after cut {run.changeAt}. From here on the recording shows what the tool did when it was kept.</p>
      )}
      <Answers s={s} cut={cut} photoCut={photoCut} costs={costs} index={index} />
      <WearChart s={s} cut={cut} path={path} taken={taken} truth={truth} max={max} />
      <h3>Was this advice right, after cut {cut}?</h3>
      <Review tool={s.tool} cut={cut} />
    </div>
  );
}
