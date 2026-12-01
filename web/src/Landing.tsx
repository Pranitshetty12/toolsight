import { useEffect, useMemo, useRef, useState } from "react";
import { Photo, pathTo, scaleMax } from "./Bench";
import { Prices, Ruler, Scale, still, Table, Trace, WearChart } from "./charts";
import { preload, type Costs, type Index, type Story } from "./data";
import { decide, lastPhoto, prices, replay, row, settle, type Run } from "./policy";
import { useStory, Waiting } from "./ui";

type Phase = "cutting" | "done";

function Verdict({ s, mine, model, fixed, why }: { s: Story; mine: Omit<Run, "log">; model: Run; fixed: Run; why: string }) {
  const rows: [string, Omit<Run, "log">][] = [
    ["You", mine],
    ["Look policy", model],
    ["Photo every 10th cut", fixed],
  ];
  const best = Math.min(...rows.map(([, r]) => r.cost));
  const says = (r: Omit<Run, "log">) =>
    r.changeAt === null ? (s.cross === null ? "never changed it" : `never changed it, ${r.worn} worn cuts`) : r.worn ? `changed after cut ${r.changeAt}, ${r.worn} cuts too late` : r.unused ? `changed after cut ${r.changeAt}, ${r.unused} cuts early` : `changed after cut ${r.changeAt}, on time`;
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <p className="lead wide">
        {s.cross === null ? `Tool ${s.tool} never crossed ${s.limit} µm.` : `Tool ${s.tool} crossed ${s.limit} µm at cut ${s.cross}.`}{" "}
        {mine.cost === best ? "Nobody did it cheaper than you." : `The cheapest of the three cost ${best.toFixed(1)}; you paid ${mine.cost.toFixed(1)}.`}
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Costs compared">
        <table>
          <thead>
            <tr>
              <th scope="col">who</th>
              <th scope="col">what happened</th>
              <th scope="col" className="num">photos</th>
              <th scope="col" className="num">cost</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([n, r]) => (
              <tr key={n}>
                <th scope="row">{n}</th>
                <td>{r.missed ? <span className="warn">{says(r)}</span> : says(r)}</td>
                <td className="num">{r.photos}</td>
                <td className="num">
                  <b>{r.cost.toFixed(1)}</b>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small">{why}</p>
    </div>
  );
}

function Game({ s, costs, why, onNext, nextLabel }: { s: Story; costs: Costs; why: string; onNext: () => void; nextLabel: string }) {
  const [cut, setCut] = useState(0);
  const [taken, setTaken] = useState<number[]>([]);
  const [paid, setPaid] = useState(0);
  const [phase, setPhase] = useState<Phase>("cutting");
  const [changed, setChanged] = useState<number | null>(null);
  const [shutter, setShutter] = useState(0);
  const [note, setNote] = useState("");
  const timer = useRef(0);
  const target = useRef(0);
  const model = useMemo(() => replay(s, costs), [s, costs]);
  const fixed = useMemo(() => replay(s, costs, "every"), [s, costs]);
  const photoCut = lastPhoto(s, taken, cut);
  const i = row(s, cut, photoCut);
  const last = cut >= s.n - 1;
  useEffect(() => () => clearInterval(timer.current), []);
  useEffect(() => preload(s, [cut, cut + 1, cut + 2, cut + 5]), [s, cut]);

  const cutOn = (k: number) => {
    setNote("");
    target.current = Math.min(s.n - 1, cut + k);
    if (still()) return setCut(target.current);
    clearInterval(timer.current);
    timer.current = window.setInterval(() => {
      setCut((c) => {
        if (c >= target.current) {
          clearInterval(timer.current);
          return c;
        }
        return c + 1;
      });
    }, 110);
  };
  const look = () => {
    clearInterval(timer.current);
    setPaid((p) => p + 1);
    if (s.photoState[cut] === "ok") {
      setTaken((t) => [...t, cut]);
      setShutter((v) => v + 1);
      setNote("");
    } else setNote(`You paid for a photo, but it cannot be used: ${s.photoState[cut] === "none" ? "none was recorded after this cut" : s.photoState[cut]}.`);
  };
  const finish = (at: number | null) => {
    clearInterval(timer.current);
    setChanged(at);
    setPhase("done");
  };
  const p = prices(s, i, costs, s.caution);
  const mine = settle(s, costs, changed, paid);
  const shown = phase === "done" ? s.n - 1 : cut;
  return (
    <div className="game">
      <p className="lead">
        {phase === "done" ? "Here is what the tool really did." : `Tool ${s.tool} is cutting. Would you stop?`}
      </p>
      {phase === "cutting" && (
        <p className="note">
          You hear it all the time. You see it only if you pay for a photo. Past {s.limit} µm every cut costs {costs.worn_cut}, every useful cut thrown away costs{" "}
          {costs.early_cut}, every photo costs {costs.photo}. Recorded laboratory data; no model saw this tool in training.
        </p>
      )}
      <div className="bench">
        <div className="top">
          <Photo s={s} photoCut={phase === "done" ? lastPhoto(s, taken, changed ?? s.n - 1) : photoCut} cut={cut} shutter={shutter} />
          <div className="side">
            <h3>{phase === "done" ? "The last thing you knew" : `After cut ${cut}`}</h3>
            <Scale s={s} cut={cut} photoCut={photoCut} max={scaleMax(s)} />
            <div className="tally">
              <span>
                photos <b>{paid}</b>
              </span>
              <span>
                cuts made <b>{cut + 1}</b> of {s.n}
              </span>
            </div>
            {phase === "cutting" ? (
              <>
                <div className="actions">
                  <button className="btn main" onClick={() => cutOn(1)} disabled={last}>
                    Keep cutting
                  </button>
                  <button className="btn" onClick={() => cutOn(5)} disabled={last}>
                    5 cuts
                  </button>
                  <button className="btn" onClick={look} disabled={photoCut === cut}>
                    Pay {costs.photo} for a photo
                  </button>
                  <button className="btn" onClick={() => finish(cut)}>
                    Change the tool
                  </button>
                </div>
                {last && (
                  <button className="btn" onClick={() => finish(null)}>
                    The recording ends here: see the result
                  </button>
                )}
                {note && <p className="small">{note}</p>}
              </>
            ) : (
              <>
                <h3>What the model would have priced here</h3>
                <Prices {...p} best={decide(s, i, costs, false, s.caution)} />
              </>
            )}
          </div>
        </div>
        <Ruler n={s.n} cut={cut} taken={taken} onCut={(c) => c > cut && phase === "cutting" && cutOn(c - cut)} label="Cuts made so far. Move right to cut on." />
        <Trace s={s} cut={cut} />
      </div>
      {phase === "done" && (
        <>
          <Verdict s={s} mine={mine} model={model} fixed={fixed} why={why} />
          <WearChart s={s} cut={shown} path={pathTo(s, taken, shown)} taken={taken} truth max={scaleMax(s)} />
          <div className="actions">
            <button className="btn main" onClick={onNext}>
              {nextLabel}
            </button>
            <a className="btn" href={`#/tool/${s.tool}`}>
              Open this tool’s story
            </a>
          </div>
          <Table caption="Your run" head={["", "value"]} rows={[["photos", paid], ["changed after cut", changed ?? "never"], ["worn cuts", mine.worn], ["useful cuts thrown away", mine.unused], ["cost", mine.cost.toFixed(1)]]} />
        </>
      )}
    </div>
  );
}

export function Try({ index, costs }: { index: Index; costs: Costs }) {
  const [round, setRound] = useState(0);
  const order = [index.landing.wrong, index.landing.right];
  const tool = order[round % 2]!;
  const { story, error } = useStory(tool);
  const why =
    tool === index.landing.wrong
      ? "Chosen by a written rule: of all tools that crossed the limit, the look policy lost most on this one."
      : "Chosen by a written rule: of the tools that crossed the limit, the median one for the look policy.";
  if (!story) return <Waiting error={error} what="the tool" />;
  return (
    <div className="sect">
      <Game key={`${tool}-${round}`} s={story} costs={costs} why={why} onNext={() => setRound((r) => r + 1)} nextLabel={round % 2 === 0 ? "Try the second tool" : "Start again"} />
    </div>
  );
}
