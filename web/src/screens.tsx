import { useMemo, useState } from "react";
import { Bench, Photo, pathTo, scaleMax, useTool } from "./Bench";
import { Dots, Label, Prices, Ruler, Scale, Table, Trace, useWidth, WearChart, type Dot } from "./charts";
import { photoUrl, type Costs, type Index, type Story } from "./data";
import { CHANGE, decide, KEEP, lastPhoto, PHOTO, prices, replay, row, sentence, UNSURE, type Action } from "./policy";
import { NotMeasured, Section, useLoad, useResult, useStory, Waiting } from "./ui";
import { loadStory } from "./data";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Any = any;

const urgency: Record<Action, number> = { [CHANGE]: 0, [UNSURE]: 1, [PHOTO]: 2, [KEEP]: 3 };

/** Where each tool is paused: two thirds through its recording, or at the change if that came first. */
function paused(s: Story, costs: Costs, at?: number) {
  const run = replay(s, costs);
  const cut = at ?? Math.min(run.changeAt ?? s.n - 1, Math.floor((s.n * 2) / 3));
  // at the change every photo it paid for is known; before that, the one asked for now is not taken yet
  const taken = run.log.filter(([c, a]) => a === PHOTO && (c < cut || (cut === run.changeAt && at === undefined))).map(([c]) => c);
  const photoCut = lastPhoto(s, taken, cut);
  const i = row(s, cut, photoCut);
  const action = decide(s, i, costs, photoCut !== cut, s.caution);
  return { s, cut, photoCut, action, text: sentence(s, cut, photoCut, action), p: prices(s, i, costs, s.caution), taken };
}

/** The stop this page opens on: the policy's look with the oldest photo behind it, over development tools. */
function opening(stories: Story[], costs: Costs) {
  let best: { s: Story; cut: number; age: number } | null = null;
  for (const s of stories) {
    if (s.role !== "development") continue;
    let last = -1;
    for (const [c, a] of replay(s, costs).log) {
      if (a !== PHOTO || s.photoState[c] !== "ok") continue;
      const plain = s.states.reasons[s.states.reason[row(s, c, last)]!] === "";
      if (plain && last >= 0 && c - last > (best?.age ?? 4)) best = { s, cut: c, age: c - last };
      last = c;
    }
  }
  return best ? paused(best.s, costs, best.cut) : null;
}

export function useStories(index: Index) {
  return useLoad<Story[]>(() => Promise.all(index.tools.map((t) => loadStory(t.tool))), index.tools.map((t) => t.tool).join());
}

function Queue({ index, costs }: { index: Index; costs: Costs }) {
  const { value, error, again } = useStories(index);
  const rows = useMemo(
    () => (value ?? []).map((s) => paused(s, costs)).sort((a, b) => urgency[a.action] - urgency[b.action] || b.p.keep - a.p.keep),
    [value, costs],
  );
  if (!value) return <Waiting error={error} what="the tools" again={again} />;
  if (!rows.length) return <p className="note">No tools have been exported yet. Run secondlook export.</p>;
  return (
    <ul className="queue">
      {rows.map((r) => (
        <li key={r.s.tool}>
          <a href={`#/tool/${r.s.tool}`}>
            <Label action={r.action} />
            <span>{r.text}</span>
            <span className="small">
              cut {r.cut} of {r.s.n}, {r.s.material === "CK45" ? "steel CK45" : "stainless 304"}
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

export function Findings({ index, costs }: { index: Index; costs: Costs }) {
  const { value, error, again } = useStories(index);
  const dev = useResult<Any>("development");
  const fin = useResult<Any>("final").value;
  const top = useMemo(() => {
    const shown = (value ?? []).filter((s) => s.photosShipped);
    const rows = shown.map((s) => paused(s, costs));
    return opening(shown, costs) ?? rows.sort((a, b) => urgency[a.action] - urgency[b.action] || b.p.keep - a.p.keep)[0];
  }, [value, costs]);
  if (!value || !top) return <Waiting error={error} what="the findings" again={again} />;
  const pol = dev.value?.policy?.policies;
  return (
    <>
      <div className="sect">
        <First key={top.s.tool} s={top.s} cut={top.cut} photoCut={top.photoCut} taken={top.taken} costs={costs} />
      </div>
      <Section title="Did stopping to look pay?">
        {pol ? (
          <p className="lead wide">
            Not on this data. Over {dev.value.tools.length} tools the models never saw, a plain sensor alarm cost {pol["sensor threshold"].cost[0]} per tool; the look policy cost{" "}
            {pol["look policy"].cost[0]}.
          </p>
        ) : (
          <NotMeasured what="the cost of each rule" />
        )}
        {pol && <PolicyDots pol={pol} />}
        {fin && pol && (
          <p>
            Then five locked tools were opened, once. The order held (sensor alarm {fin.policy.policies["sensor threshold"].cost[0]}, look policy {fin.policy.policies["look policy"].cost[0]}) but the model
            did worse: its 90% range held the expert’s reading {Math.round(fin.coverage.all["with photo"][0] * 100)}% of the time, against {Math.round(dev.value.coverage.all["with photo"][0] * 100)}% before, and the one tool
            that wore past the limit was not warned in time. <a href="#/report">The full report</a>.
          </p>
        )}
        <p className="note">
          Costs are assumptions: a photo {index.costs.photo}, a worn cut {index.costs.worn_cut}, a useful cut thrown away {index.costs.early_cut}. <a href="#/report">See every comparison</a>{" "}
          or <a href="#/costs">change the costs</a>.
        </p>
      </Section>
      <Section title="The other tools, most urgent first" note="Each recording is paused two thirds of the way through, or where the policy changed the tool.">
        <Queue index={index} costs={costs} />
      </Section>
    </>
  );
}

function First({ s, cut: start, taken: before, costs }: { s: Story; cut: number; photoCut: number; taken: number[]; costs: Costs }) {
  const t = useTool(s, costs, start);
  const [looked, setLooked] = useState<number[]>(before);
  const [shutter, setShutter] = useState(0);
  const photoCut = lastPhoto(s, looked, t.cut);
  const i = row(s, t.cut, photoCut);
  const action = decide(s, i, costs, photoCut !== t.cut, s.caution);
  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div style={{ display: "grid", gap: 10 }}>
        <Label action={action} />
        <h1 className="lead wide" aria-live="polite">
          {sentence(s, t.cut, photoCut, action)}
        </h1>
      </div>
      <div className="bench">
        <div className="top">
          <Photo s={s} photoCut={photoCut} cut={t.cut} shutter={shutter} />
          <div className="side">
            <h3>What they mean together</h3>
            <Scale s={s} cut={t.cut} photoCut={photoCut} max={scaleMax(s)} />
            <h3>What each choice is expected to cost</h3>
            <Prices {...prices(s, i, costs, s.caution)} best={action} taken={photoCut === t.cut} />
            <div className="actions">
              <button
                className="btn main"
                disabled={photoCut === t.cut || s.photoState[t.cut] !== "ok"}
                onClick={() => {
                  setLooked([...looked.filter((c) => c < t.cut), t.cut]);
                  setShutter((v) => v + 1);
                }}
              >
                Take the photo
              </button>
              <a className="btn" href={`#/tool/${s.tool}`}>
                Open the story
              </a>
              <a className="btn" href="#/try">
                Would you stop?
              </a>
            </div>
          </div>
        </div>
        <Ruler n={s.n} cut={t.cut} taken={looked} onCut={t.go} label={`Cut of tool ${s.tool}`} />
        <Trace s={s} cut={t.cut} />
      </div>
    </div>
  );
}

const NAMES: [string, string][] = [
  ["perfect hindsight", "perfect hindsight"],
  ["sensor threshold", "sensor alarm"],
  ["every 10th cut", "photo every 10th"],
  ["random looks", "random looks"],
  ["never look", "never look"],
  ["look policy", "look policy"],
  ["look policy, no caution", "policy, untuned"],
  ["cut number", "fixed cut number"],
  ["always look", "always look"],
];

function PolicyDots({ pol }: { pol: Any }) {
  const rows: Dot[] = NAMES.filter(([k]) => pol[k]).map(([k, n]) => ({ name: n, mean: pol[k].cost[0], low: pol[k].cost[1], high: pol[k].cost[2], bold: k === "look policy" }));
  return <Dots rows={rows.sort((a, b) => a.mean - b.mean)} unit="cost per tool" caption="Cost per tool of each rule" />;
}

export function Tools({ index, costs }: { index: Index; costs: Costs }) {
  return (
    <Section title="Tools by urgency" note={`${index.tools.length} tools, each predicted by models that never saw it.`}>
      <Queue index={index} costs={costs} />
    </Section>
  );
}

export function ToolStory({ index, tool, costs }: { index: Index; tool: number; costs: Costs }) {
  const meta = index.tools.find((t) => t.tool === tool);
  const { story, error, again } = useStory(tool);
  if (!meta)
    return (
      <Section title={`There is no tool ${tool} here`}>
        <p>
          Tools on file: {index.tools.map((t) => t.tool).join(", ")}. <a href="#/tools">Go to the list</a>.
        </p>
      </Section>
    );
  if (!story) return <Waiting error={error} what={`tool ${tool}`} again={again} />;
  return (
    <>
      <div className="sect">
        <p className="note">
          Tool {tool}, {story.material === "CK45" ? "steel CK45" : "stainless steel 304"}, {story.n} cuts.{" "}
          {story.role === "final" ? "A final tool: opened once, after everything was frozen." : `Held out: trained on tools ${story.trainedOn.join(", ")}.`}
        </p>
        <Bench key={tool} s={story} costs={costs} index={index} />
      </div>
      <Evidence s={story} />
    </>
  );
}

function Evidence({ s }: { s: Story }) {
  const [cut, setCut] = useState(Math.floor((s.n * 2) / 3));
  const push = s.push[cut]!;
  const top = Math.max(20, ...s.push.flat().map(Math.abs));
  return (
    <Section title="What the sensors heard" note="How far each channel pushed the sensor estimate up or down, against an average cut in training. It explains the model, not the tool.">
      <label className="small">
        Cut {cut}
        <input type="range" min={0} max={s.n - 1} value={cut} onChange={(e) => setCut(Number(e.target.value))} style={{ width: "100%", accentColor: "var(--ink)" }} aria-label="Cut for sensor evidence" />
      </label>
      <div className="prices">
        {s.pushNames.map((n, k) => (
          <div className="price" key={n} style={{ gridTemplateColumns: "140px minmax(0,1fr) 70px" }}>
            <span>{n}</span>
            <span className="track">
              <span style={{ position: "absolute", left: "50%", top: 0, bottom: 0, width: 1, background: "var(--ink)" }} />
              <span style={{ position: "absolute", top: 2, bottom: 2, background: "var(--heard)", left: push[k]! < 0 ? `${50 + (push[k]! / top) * 50}%` : "50%", width: `${(Math.abs(push[k]!) / top) * 50}%` }} />
            </span>
            <output>
              {push[k]! > 0 ? "+" : ""}
              {push[k]} µm
            </output>
          </div>
        ))}
      </div>
      <p className="small">
        Sensors {s.sensor[cut] ?? "none"}, photo model {s.photo[cut] ?? "no photo"}, OpenCV measurement {s.opencv[cut] ?? "no photo"}, cut number alone {s.cutModel[cut]}, expert {s.wear[cut] ?? "not measured"}{" "}
        {s.wear[cut] != null && `µm (${(s.wearType[cut] || "type not given").replace("_", " ")})`}.
      </p>
    </Section>
  );
}

export function Camera({ index }: { index: Index }) {
  const [tool, setTool] = useState(index.tools.find((t) => t.photosShipped)?.tool ?? index.tools[0]!.tool);
  const { story: s, error, again } = useStory(tool);
  const [moved, setMoved] = useState(true);
  return (
    <Section title="Camera evidence" note="Every tenth photo of a tool, cut out and placed by the corner the software found. No per-set crop is used.">
      <ToolPick index={index} tool={tool} onTool={setTool} shipped />
      {s && s.heat?.length ? (
        <button className="btn" style={{ justifySelf: "start" }} aria-pressed={moved} onClick={() => setMoved((v) => !v)}>
          What moved the model
        </button>
      ) : null}
      {!s ? (
        <Waiting error={error} what="the photos" again={again} />
      ) : (
        <div className="photos">
          {s.photoState.map((p, c) =>
            c % 10 ? null : (
              <figure key={c}>
                <div className="photo">
                  {p === "ok" && s.photosShipped ? <img loading="lazy" src={photoUrl(tool, c)} alt={`Edge after cut ${c}, expert reading ${s.wear[c] ?? "missing"} micrometers`} /> : <div className="void">{p === "none" ? "no photo after this cut" : p === "ok" ? "not in the sample" : `rejected: ${p}`}</div>}
                  {moved && <Heat s={s} cut={c} />}
                </div>
                <figcaption className="small">
                  Cut {c}. Photo model {s.photo[c] ?? "none"}, OpenCV {s.opencv[c] ?? "none"}, expert {s.wear[c] ?? "none"} µm. Sharpness {s.sharpness[c] ?? "none"}.
                </figcaption>
              </figure>
            ),
          )}
        </div>
      )}
      {s && !s.heat?.length && (
        <p className="note">
          Maps of what moved the photo model are hidden. They failed their sanity test: they look too much like the maps of a model trained on shuffled labels.
        </p>
      )}
      <p className="note">
        There are no wear masks and no verified image scale in the data, so no measurement here is called micrometers of image and no segmentation is claimed. The photo models were
        taught the expert’s numbers.
      </p>
    </Section>
  );
}

function Heat({ s, cut }: { s: Story; cut: number }) {
  const h = s.heat?.find((x) => x.cut === cut);
  if (!h) return null;
  const top = Math.max(1, ...h.grid.map(Math.abs));
  return (
    <svg viewBox={`0 0 ${h.cols} ${h.rows}`} preserveAspectRatio="none" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} role="img" aria-label="Regions whose removal moved the photo model most. Not proof of wear.">
      {h.grid.map((v, k) =>
        Math.abs(v) < top * 0.35 ? null : <rect key={k} x={(k % h.cols) + 0.04} y={Math.floor(k / h.cols) + 0.04} width={0.92} height={0.92} fill="none" stroke="#f3efe6" strokeWidth={0.02 + 0.06 * (Math.abs(v) / top)} strokeDasharray={v < 0 ? "0.12 0.08" : undefined} />,
      )}
    </svg>
  );
}

function ToolPick({ index, tool, onTool, shipped }: { index: Index; tool: number; onTool: (t: number) => void; shipped?: boolean }) {
  return (
    <label className="small" style={{ display: "flex", gap: 10, alignItems: "center" }}>
      Tool
      <select className="btn" value={tool} onChange={(e) => onTool(Number(e.target.value))}>
        {index.tools.filter((t) => !shipped || t.photosShipped).map((t) => (
          <option key={t.tool} value={t.tool} style={{ color: "#171511" }}>
            {t.tool} ({t.material === "CK45" ? "steel" : "stainless"})
          </option>
        ))}
      </select>
    </label>
  );
}

export function Agreement({ index }: { index: Index }) {
  const { value, error, again } = useStories(index);
  const [ref, w] = useWidth<HTMLDivElement>();
  const [tool, setTool] = useState(0);
  if (!value) return <Waiting error={error} what="the readings" again={again} />;
  const pts = value
    .filter((s) => !tool || s.tool === tool)
    .flatMap((s) => s.sensor.map((v, c) => ({ s, c, heard: v, saw: s.photo[c], wear: s.wear[c] })))
    .filter((p) => p.heard != null && p.saw != null) as { s: Story; c: number; heard: number; saw: number; wear: number | null }[];
  const max = 450;
  const W = Math.min(Math.max(w, 10), 720);
  const H = Math.min(W, 560);
  const x = (v: number) => 46 + (Math.min(v, max) / max) * (W - 60);
  const y = (v: number) => H - 34 - (Math.min(v, max) / max) * (H - 50);
  const off = pts.filter((p) => Math.abs(p.heard - p.saw) > p.s.gapLimit);
  return (
    <Section title="Do they agree?" note="Each mark is one cut with a photo. Inside the dashed lines the two sources differ by no more than expected on training tools. Outside, trust is lowered and the range widened.">
      <label className="small" style={{ display: "flex", gap: 10, alignItems: "center" }}>
        Tool
        <select className="btn" value={tool} onChange={(e) => setTool(Number(e.target.value))}>
          <option value={0}>all</option>
          {index.tools.map((t) => (
            <option key={t.tool} value={t.tool} style={{ color: "#171511" }}>{t.tool}</option>
          ))}
        </select>
      </label>
      <p>
        <b>{off.length}</b> of {pts.length} disagree by more than expected ({Math.round((off.length / Math.max(1, pts.length)) * 100)}%).
      </p>
      <div className="chart" ref={ref}>
        <svg viewBox={`0 0 ${W} ${H}`} style={{ maxWidth: W }} height={H} role="img" aria-label="Sensor estimate against photo estimate">
          {[0, 100, 200, 300, 400].map((v) => (
            <g key={v}>
              <line x1={x(0)} x2={x(max)} y1={y(v)} y2={y(v)} stroke="var(--hair)" strokeWidth="0.8" />
              <text x={38} y={y(v) + 4} textAnchor="end">{v}</text>
              <text x={x(v)} y={H - 14} textAnchor="middle">{v}</text>
            </g>
          ))}
          <text x={x(max)} y={H - 1} textAnchor="end">heard, µm</text>
          <text x={4} y={12}>saw, µm</text>
          <line x1={x(0)} y1={y(0)} x2={x(max)} y2={y(max)} stroke="var(--ink)" />
          {tool !== 0 && pts[0] && [1, -1].map((k) => (
            <line key={k} x1={x(Math.max(0, -k * pts[0]!.s.gapLimit))} y1={y(Math.max(0, k * pts[0]!.s.gapLimit))} x2={x(max - Math.max(0, k * pts[0]!.s.gapLimit))} y2={y(max - Math.max(0, -k * pts[0]!.s.gapLimit))} stroke="var(--ink)" strokeDasharray="5 4" />
          ))}
          {pts.map((p, k) => {
            const bad = Math.abs(p.heard - p.saw) > p.s.gapLimit;
            const worn = (p.wear ?? 0) >= p.s.limit;
            return worn ? (
              <path key={k} d={`M${x(p.heard)} ${y(p.saw) - 5}l5 9h-10z`} fill={bad ? "var(--warn)" : "none"} stroke="var(--warn)" strokeWidth="1.3" />
            ) : (
              <circle key={k} cx={x(p.heard)} cy={y(p.saw)} r="3" fill={bad ? "var(--ink)" : "none"} stroke="var(--ink)" strokeWidth="1" opacity="0.75" />
            );
          })}
        </svg>
        <div className="legend">
          <span><svg viewBox="0 0 26 14"><circle cx="13" cy="7" r="4" fill="none" stroke="var(--ink)" /></svg>not worn</span>
          <span><svg viewBox="0 0 26 14"><path d="M13 1l6 11H7z" fill="none" stroke="var(--warn)" strokeWidth="1.4" /></svg>expert says worn</span>
          <span>filled: they disagree</span>
        </div>
      </div>
      <Table caption="Disagreements, by tool" head={["tool", "cuts with both", "disagree", "expected gap µm"]} rows={value.map((s) => [s.tool, pts.filter((p) => p.s === s).length, off.filter((p) => p.s === s).length, s.gapLimit])} />
    </Section>
  );
}

export function CostExplorer({ index, costs, setCosts }: { index: Index; costs: Costs; setCosts: (c: Costs) => void }) {
  const { value, error, again } = useStories(index);
  const rows = useMemo(() => {
    if (!value) return [];
    return value.map((s) => ({ s, p: replay(s, costs), e: replay(s, costs, "every"), n: replay(s, costs, "never"), a: replay(s, costs, "always") }));
  }, [value, costs]);
  const mean = (f: (r: (typeof rows)[number]) => number) => rows.reduce((t, r) => t + f(r), 0) / Math.max(1, rows.length);
  const knobs: [keyof Costs, string, number, number][] = [
    ["photo", "Stopping for a photo", 8, 0.25],
    ["worn_cut", "Each cut made with a worn tool", 16, 0.5],
    ["early_cut", "Each useful cut thrown away", 2, 0.05],
  ];
  const all: [string, number, number, number][] = [
    ["look policy", mean((r) => r.p.cost), mean((r) => r.p.photos), rows.filter((r) => r.p.missed).length],
    ["photo every 10th", mean((r) => r.e.cost), mean((r) => r.e.photos), rows.filter((r) => r.e.missed).length],
    ["never look", mean((r) => r.n.cost), 0, rows.filter((r) => r.n.missed).length],
    ["always look", mean((r) => r.a.cost), mean((r) => r.a.photos), rows.filter((r) => r.a.missed).length],
  ];
  const best = Math.min(...all.map((r) => r[1]));
  return (
    <Section title="What if your costs are different?" note="Assumptions, not measurements. Every run on every tool is replayed in your browser as you move them.">
      <div className="two">
        <div className="knobs">
          {knobs.map(([k, name, max, step]) => (
            <label key={k}>
              <span>
                {name}: <b>{costs[k]}</b>
              </span>
              <input type="range" min={step} max={max} step={step} value={costs[k]} onChange={(e) => setCosts({ ...costs, [k]: Number(e.target.value) })} />
            </label>
          ))}
          <button className="btn" style={{ justifySelf: "start" }} onClick={() => setCosts(index.costs)}>
            Back to the preregistered costs
          </button>
        </div>
        {!value ? (
          <Waiting error={error} what="the replays" again={again} />
        ) : (
          <div className="scroll" tabIndex={0} role="region" aria-label="Cost of each rule">
            <table>
              <thead>
                <tr>
                  <th scope="col">rule</th>
                  <th scope="col" className="num">cost per tool</th>
                  <th scope="col" className="num">photos per tool</th>
                  <th scope="col" className="num">worn tools missed</th>
                </tr>
              </thead>
              <tbody>
                {all.map(([n, c, p, m]) => (
                  <tr key={n}>
                    <th scope="row">{n}{c === best ? " (cheapest)" : ""}</th>
                    <td className="num">{c.toFixed(1)}</td>
                    <td className="num">{p.toFixed(1)}</td>
                    <td className="num">{m}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="small" style={{ paddingTop: 10 }}>
              Each tool’s caution stays as it was chosen on training tools at the preregistered costs. The sensor alarm is tuned again for each cost and is in the{" "}
              <a href="#/report">report</a>; it beat all of these at almost every setting.
            </p>
          </div>
        )}
      </div>
      {value && (
        <>
          <h3>What changed, tool by tool</h3>
          <div className="scroll" tabIndex={0} role="region" aria-label="Runs by tool">
            <table>
              <thead>
                <tr>
                  <th scope="col">tool</th>
                  <th scope="col">crossed at</th>
                  <th scope="col">policy changed at</th>
                  <th scope="col" className="num">photos</th>
                  <th scope="col" className="num">cost</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.s.tool}>
                    <th scope="row"><a href={`#/tool/${r.s.tool}`}>tool {r.s.tool}</a></th>
                    <td>{r.s.cross ?? "never"}</td>
                    <td>{r.p.missed ? <span className="warn">{r.p.changeAt ?? "never"}, too late</span> : (r.p.changeAt ?? "never")}</td>
                    <td className="num">{r.p.photos}</td>
                    <td className="num">{r.p.cost.toFixed(1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Section>
  );
}

export function LiveReplay({ index, costs }: { index: Index; costs: Costs }) {
  const [tool, setTool] = useState(index.tools[0]!.tool);
  const { story, error, again } = useStory(tool);
  return (
    <Section title="Replay" note="A recorded run, played cut by cut with the policy’s own decisions. Photos appear only when the policy pays for them.">
      <ToolPick index={index} tool={tool} onTool={setTool} />
      {story ? <Player key={tool} s={story} costs={costs} /> : <Waiting error={error} what="the run" again={again} />}
    </Section>
  );
}

function Player({ s, costs }: { s: Story; costs: Costs }) {
  const run = useMemo(() => replay(s, costs), [s, costs]);
  const [cut, setCut] = useState(0);
  const [timer, setTimer] = useState(0);
  const end = run.changeAt ?? s.n - 1;
  const taken = run.log.filter(([c, a]) => a === PHOTO && c <= cut).map(([c]) => c);
  const photoCut = lastPhoto(s, taken, cut);
  const i = row(s, cut, photoCut);
  const here = run.log.filter(([c]) => c === cut).map(([, a]) => a);
  const stop = () => {
    clearInterval(timer);
    setTimer(0);
  };
  const play = () => {
    if (timer) return stop();
    if (cut >= end) setCut(0);
    const id = window.setInterval(() => {
      setCut((c) => {
        if (c >= end) {
          clearInterval(id);
          setTimer(0);
          return c;
        }
        return c + 1;
      });
    }, 220);
    setTimer(id);
  };
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div className="actions">
        <button className="btn main" onClick={play}>{timer ? "Pause" : cut >= end ? "Play again" : "Play"}</button>
        <button className="btn" onClick={() => { stop(); setCut(Math.max(0, cut - 1)); }}>Back one cut</button>
        <button className="btn" onClick={() => { stop(); setCut(Math.min(end, cut + 1)); }}>On one cut</button>
      </div>
      <div className="bench">
        <div className="top">
          <Photo s={s} photoCut={photoCut} cut={cut} shutter={taken.length} />
          <div className="side">
            <h3>Cut {cut}: {here.length ? here.join(", then ").toLowerCase() : "keep cutting"}</h3>
            <Scale s={s} cut={cut} photoCut={photoCut} max={scaleMax(s)} />
            <Prices {...prices(s, i, costs, s.caution)} best={here.at(-1) ?? KEEP} />
          </div>
        </div>
        <Ruler n={s.n} cut={cut} taken={taken} end={end} onCut={(c) => { stop(); setCut(Math.min(c, end)); }} label="Cut in the replay" />
        <Trace s={s} cut={cut} />
      </div>
      <WearChart s={s} cut={cut} path={pathTo(s, taken, cut)} taken={taken} truth={cut >= end} max={scaleMax(s)} />
      <Table caption="Decisions that were not keep cutting" head={["cut", "decision"]} rows={run.log.map(([c, a]) => [c, a])} />
    </div>
  );
}

