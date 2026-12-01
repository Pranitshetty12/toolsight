import { useState } from "react";
import { Dots, Table, useWidth, type Dot } from "./charts";
import { photoUrl, type Index, type Story } from "./data";
import { replay } from "./policy";
import { useStories } from "./screens";
import { NotMeasured, Section, useResult, Waiting } from "./ui";

type Any = any; // result files are checked by the engine tests
const WEAR: [string, string][] = [
  ["cut number", "cut number alone"],
  ["opencv", "OpenCV measurement"],
  ["photo", "photo alone"],
  ["sensors", "sensors alone"],
  ["average", "fusion: average (kept)"],
  ["late fusion", "fusion: XGBoost"],
  ["old photo", "fusion, photo 12+ cuts old"],
];
const interval = (v: (number | null)[]) => (v[0] == null ? "not applicable" : `${v[0]} (${v[1]} to ${v[2]})`);

function wearDots(m: Any): Dot[] {
  return WEAR.filter(([k]) => m[k]).map(([k, n]) => ({ name: n, mean: m[k].mean, low: m[k].low, high: m[k].high, bold: k === "average" }));
}

function Sweep({ sweep }: { sweep: Any }) {
  const [knob, setKnob] = useState("photo");
  const [ref, w] = useWidth<HTMLDivElement>();
  const rows: Any[] = sweep[knob] ?? [];
  const lines: [string, string, number, string][] = [
    ["look policy", "look policy", 3, ""],
    ["sensor threshold", "sensor alarm", 1.6, "7 4"],
    ["every 10th cut", "photo every 10th", 1.6, "2 3"],
    ["never look", "never look", 1.6, "10 3 2 3"],
    ["cut number", "fixed cut number", 1, ""],
  ];
  const max = Math.max(1, ...rows.flatMap((r) => lines.map(([k]) => r.all[k] ?? 0)));
  const H = 280;
  const right = w < 560 ? 110 : 150;
  const x = (k: number) => 44 + (k / Math.max(1, rows.length - 1)) * Math.max(10, w - 44 - right);
  const y = (v: number) => H - 30 - (v / max) * (H - 46);
  const ends = lines.map(([k, n]) => ({ n, v: rows.at(-1)?.all[k] ?? 0 })).sort((a, b) => a.v - b.v);
  let prev = Infinity;
  const place = new Map<string, number>();
  for (const e of ends) {
    const at = Math.min(y(e.v) + 4, prev - 16);
    place.set(e.n, at);
    prev = at;
  }
  const names: Record<string, string> = { photo: "price of a photo", worn_cut: "price of a worn cut", early_cut: "price of a useful cut thrown away" };
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div className="actions">
        {Object.keys(names).map((k) => (
          <button key={k} className="btn" aria-pressed={k === knob} onClick={() => setKnob(k)}>
            {names[k]}
          </button>
        ))}
      </div>
      <div className="chart" ref={ref}>
        <svg viewBox={`0 0 ${Math.max(w, 10)} ${H}`} height={H} role="img" aria-label={`Cost per tool as the ${names[knob]} changes`}>
          {[0, 0.25, 0.5, 0.75, 1].map((f) => (
            <g key={f}>
              <line x1={44} x2={w - right} y1={y(max * f)} y2={y(max * f)} stroke="var(--hair)" strokeWidth="0.8" />
              <text x={38} y={y(max * f) + 4} textAnchor="end">{Math.round(max * f)}</text>
            </g>
          ))}
          {rows.map((r, k) => (
            <text key={k} x={x(k)} y={H - 10} textAnchor="middle">{r.value}</text>
          ))}
          {lines.map(([k, n, sw, dash]) => (
            <g key={k}>
              <path d={rows.map((r, j) => `${j ? "L" : "M"}${x(j)} ${y(r.all[k])}`).join("")} fill="none" stroke="var(--ink)" strokeWidth={sw} strokeDasharray={dash} opacity={k === "cut number" ? 0.45 : 1} />
              <text className={k === "look policy" ? "strong" : ""} x={w - right + 8} y={place.get(n)}>{n}</text>
            </g>
          ))}
        </svg>
        <Table caption={`Cost per tool by ${names[knob]}`} head={[names[knob]!, ...lines.map((l) => l[1]), "look policy wins"]} rows={rows.map((r) => [r.value, ...lines.map(([k]) => r.all[k]), r.wins ? "yes" : "no"])} />
      </div>
    </div>
  );
}

export function Report(_: { index: Index }) {
  const dev = useResult<Any>("development");
  const gate = useResult<Any>("gate");
  const fin = useResult<Any>("final");
  const nona = useResult<Any>("nonastreda");
  const shift = useResult<Any>("shift");
  const d = dev.value;
  if (!d) return <Waiting error={dev.error} what="the report" again={dev.again} />;
  const g = d.wear.gain;
  const sig = (v: number[]) => v[1]! > 0 || v[2]! < 0;
  const warn = d.warning["photo every cut, limit 200, horizon 10"];
  const cov = d.coverage;
  const pol = d.policy;
  return (
    <>
      <Section title="Does fusion earn its place?">
        <p className="lead wide">
          {sig(g["average - sensors"]) ? "Yes." : "Barely."} The average of sensors and photo is off by {d.wear.mae.all.average.mean} µm, sensors alone by {d.wear.mae.all.sensors.mean} µm
          {sig(g["average - sensors"]) ? "." : ", and the difference could be zero."}
        </p>
        <p className="note">
          Mean absolute error over {d.tools.length} development tools, each held out in turn, five seeds, {d.wear.rows} photos. Average minus sensors: {interval(g["average - sensors"])} µm, 95%
          interval over tools. Against cut number alone: {interval(g["average - cut number"])} µm, which is a real gain. With nine tools every interval is wide.
        </p>
        <Dots rows={wearDots(d.wear.mae.all)} unit="µm" caption="Error on all photos" />
      </Section>
      <Section title="Five locked tools, opened once">
        {fin.value ? <FinalPart f={fin.value} d={d} /> : <NotMeasured what="tools 7, 9, 10, 14 and 15, locked until everything else is frozen" error={fin.error} />}
      </Section>
      <Section title="Worn tools, separately" note={`Photos the expert put at ${200} µm or more, on ${d.wear.mae.worn.average.tools} tools. Every model calls them less worn than they are: the kept average by ${Math.abs(d.wear.bias_worn.average)} µm.`}>
        <Dots rows={wearDots(d.wear.mae.worn)} unit="µm" caption="Error on worn tools" />
      </Section>
      <Section title="Does the fusion really use the photos?">
        {gate.value ? (
          <>
            <p className="note">Yes. Swapping in the wrong photo makes it worse, shuffled labels leave no skill, and a planted leak stops training.</p>
            <Dots
              zero
              unit="µm"
              caption="Extra error of the kept average when the photo is wrong"
              rows={[
                ["photo of another tool", "control: other tool (average) - average"],
                ["photo of another stage", "control: other stage (average) - average"],
                ["photo 12+ cuts old", "average, old photo - average"],
              ].map(([n, k]) => ({ name: n!, mean: gate.value.paired[k!].diff, low: gate.value.paired[k!].low, high: gate.value.paired[k!].high }))}
            />
            <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
              {Object.entries(gate.value.checks).map(([k, v]) => (
                <li key={k}>
                  {k}: {v ? "yes" : "NO"}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <NotMeasured what="the controls" error={gate.error} />
        )}
      </Section>
      <Section title="Does stopping to look pay?">
        <p className="note">
          Not here. The look policy cost {interval(pol.policies["look policy"].cost)} per tool and the sensor alarm {interval(pol.policies["sensor threshold"].cost)}. Look policy minus sensor
          alarm: {interval(pol["look policy minus"]["sensor threshold"])}. It beat looking always ({interval(pol["look policy minus"]["always look"])}).
        </p>
        <div className="scroll" tabIndex={0} role="region" aria-label="Rules compared">
          <table>
            <thead>
              <tr>
                <th scope="col">rule</th>
                <th scope="col" className="num">cost per tool (95%)</th>
                <th scope="col" className="num">photos</th>
                <th scope="col" className="num">worn cuts</th>
                <th scope="col" className="num">useful cuts lost</th>
                <th scope="col" className="num">worn tools missed</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries<Any>(pol.policies).sort((a, b) => a[1].cost[0] - b[1].cost[0]).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{k === "sensor threshold" ? "sensor alarm" : k}</th>
                  <td className="num">{interval(v.cost)}</td>
                  <td className="num">{v["photos per tool"]}</td>
                  <td className="num">{v["worn cuts per tool"]}</td>
                  <td className="num">{v["unused cuts per tool"]}</td>
                  <td className="num">{v["worn tools missed"]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>Where it loses as costs change</h3>
        <Sweep sweep={d.sweep} />
      </Section>
      <Section title="Warning in time">
        <p className="note">
          Target, set before training: 85% recall at 70% precision for crossing within 10 cuts. {warn.target_met ? "Met." : "Missed."} With a photo every cut, recall was {interval(warn.recall)} and precision{" "}
          {interval(warn.precision)}: it rings early and often, {warn["false alarms per tool"]} false alarms per tool.
        </p>
        <div className="scroll" tabIndex={0} role="region" aria-label="Warning results">
          <table>
            <thead>
              <tr>
                <th scope="col">setting</th>
                <th scope="col" className="num">recall</th>
                <th scope="col" className="num">precision</th>
                <th scope="col" className="num">crossed</th>
                <th scope="col" className="num">missed</th>
                <th scope="col" className="num">false alarms per tool</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries<Any>(d.warning).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{k}</th>
                  <td className="num">{interval(v.recall)}</td>
                  <td className="num">{interval(v.precision)}</td>
                  <td className="num">{v["tools that crossed"]}</td>
                  <td className="num">{v.missed}</td>
                  <td className="num">{v["false alarms per tool"]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <Section title="Are the ranges honest?">
        <p className="note">
          Aim: 90%. With a photo the range held the expert’s reading {Math.round(cov.all["with photo"][0] * 100)}% of the time, {Math.round(cov.worn["with photo"][0] * 100)}% for worn tools. Without a photo:{" "}
          {Math.round(cov.all["no photo"][0] * 100)}% and {Math.round(cov.worn["no photo"][0] * 100)}%. They are wide, {cov.all["width with photo"]} µm on average, and on the locked tools above they were still too narrow. Forecast ranges held{" "}
          {Math.round(cov.remaining["coverage of 10-90% range"][0] * 100)}% of true remaining lives where 80% was the aim, at a median width of {cov.remaining["median width in cuts"]} cuts, too wide to plan with.
        </p>
        <p className="note">
          When sensors and photo disagreed ({Math.round(cov.disagreement.share * 100)}% of photos) the error was {cov.disagreement["mae when they disagree"]} µm against{" "}
          {cov.disagreement["mae when they agree"]} µm when they agreed.
        </p>
        <Table caption="Range coverage" head={["", "with photo", "no photo", "width with photo", "width no photo", "tools"]} rows={["all", "worn", "not worn"].map((k) => [k, interval(cov[k]["with photo"]), interval(cov[k]["no photo"]), cov[k]["width with photo"], cov[k]["width no photo"], cov[k].tools])} />
      </Section>
      <Section title="Unfamiliar material">{shift.value ? <ShiftPart v={shift.value} /> : <NotMeasured what="training on one material and testing on the other" error={shift.error} />}</Section>
      <Section title="The same method on other data (Nonastreda)" note="A different machine with different sensors, retrained there with one tool left out. Never mixed with the numbers above.">
        {nona.value ? <NonaPart v={nona.value} /> : <NotMeasured what="Nonastreda" error={nona.error} />}
      </Section>
    </>
  );
}

function FinalPart({ f, d }: { f: Any; d: Any }) {
  const p = f.policy.policies;
  const c = (x: Any) => Math.round(x.coverage.all["with photo"][0] * 100);
  const w = f.warning["photo every cut, limit 200, horizon 10"];
  return (
    <>
      <p className="lead wide">
        It did worse there: {f.wear.mae.all.average.mean} µm instead of {d.wear.mae.all.average.mean}, and the 90% range held {c(f)}% of readings instead of {c(d)}%.
      </p>
      <p className="note">
        {f.tools.length} tools ({f.tools.join(", ")}), models trained on all nine development tools. Frozen at {String(f.frozen?.code ?? "").slice(0, 12)}. Only {f.warning["photo every cut, limit 200, horizon 10"]["tools that crossed"]} of
        them crossed 200 µm, so this says much about error and false alarms and little about catching worn tools.
      </p>
      <Dots rows={wearDots(f.wear.mae.all)} unit="µm" caption="Error on the final tools" />
      <Table caption="Rules on the final tools" head={["rule", "cost per tool", "photos", "worn cuts", "useful cuts lost", "missed"]} rows={Object.entries<Any>(p).sort((a, b) => a[1].cost[0] - b[1].cost[0]).map(([k, v]) => [k, interval(v.cost), v["photos per tool"], v["worn cuts per tool"], v["unused cuts per tool"], v["worn tools missed"]])} />
      <p className="note">
        The warning caught {interval(w.recall)} of what it should have and rang falsely {w["false alarms per tool"]} times per tool. Average minus sensors: {interval(f.wear.gain["average - sensors"])} µm, again
        not clearly different from zero; against cut number alone {interval(f.wear.gain["average - cut number"])} µm. Nine training tools are too few for ranges that hold on any new one.
      </p>
    </>
  );
}

function ShiftPart({ v }: { v: Any }) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Material shift">
      <table>
        <thead>
          <tr>
            <th scope="col">trained on, tested on</th>
            <th scope="col" className="num">error, µm</th>
            <th scope="col" className="num">same tools, usual training</th>
            <th scope="col" className="num">says CAN’T TELL</th>
            <th scope="col" className="num">range coverage</th>
          </tr>
        </thead>
        <tbody>
          {v.rows.map((r: Any) => (
            <tr key={r.name}>
              <th scope="row">{r.name}</th>
              <td className="num">{interval(r.average)}</td>
              <td className="num">{r.usual ? interval(r.usual) : "not applicable"}</td>
              <td className="num">{Math.round(r.cant_tell * 100)}%</td>
              <td className="num">{Math.round(r.coverage * 100)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function NonaPart({ v }: { v: Any }) {
  return (
    <>
      <p className="note">{v.sentence}</p>
      <Dots rows={v.rows.map((r: Any) => ({ name: r.name, mean: r.mean, low: r.low, high: r.high, bold: r.name.startsWith("fusion") }))} unit="µm" caption="Flank wear error on Nonastreda" />
    </>
  );
}

export function Mistakes({ index, costs }: { index: Index; costs: Story["replays"][number]["costs"] }) {
  const dev = useResult<Any>("development");
  const { value, error, again } = useStories(index);
  if (!dev.value || !value) return <Waiting error={dev.error || error} what="the mistakes" again={again} />;
  const runs = value.map((s) => ({ s, r: replay(s, costs) }));
  const missed = runs.filter((x) => x.r.missed);
  const early = runs.filter((x) => x.r.unused > 0).sort((a, b) => b.r.unused - a.r.unused);
  const alarms: Any[] = dev.value.warning_per_tool;
  const e = dev.value.errors;
  return (
    <>
      <Section title="Every worn tool the policy missed">
        {missed.length === 0 ? <p>None at these costs. Change the costs and some appear.</p> : (
          <div className="photos">
            {missed.map(({ s, r }) => (
              <figure key={s.tool}>
                <Edge s={s} cut={s.cross!} />
                <figcaption>
                  <b className="warn">Tool {s.tool}</b>: crossed at cut {s.cross}, {r.changeAt === null ? "never changed" : `changed after cut ${r.changeAt}`}, {r.worn} worn cuts. <a href={`#/tool/${s.tool}`}>Open</a>
                </figcaption>
              </figure>
            ))}
          </div>
        )}
      </Section>
      <Section title="Every change that came too early" note="A useful cut thrown away is a mistake too.">
        <Table open caption="Changed early" head={["tool", "changed after", "crossed at", "useful cuts lost"]} rows={early.map(({ s, r }) => [s.tool, r.changeAt!, s.cross ?? "never", r.unused])} />
        <p>
          {early.length} of {runs.length} tools, {early.reduce((t, x) => t + x.r.unused, 0)} useful cuts in total.
        </p>
      </Section>
      <Section title="False alarms, tool by tool" note="The 10-cut warning with a photo at every cut. An alarm is false when the tool did not cross within the next 10 cuts.">
        <div className="scroll" tabIndex={0} role="region" aria-label="False alarms">
          <table>
            <thead>
              <tr>
                <th scope="col">tool</th>
                <th scope="col">crossed at</th>
                <th scope="col">first alarm</th>
                <th scope="col" className="num">alarms</th>
                <th scope="col" className="num">false</th>
                <th scope="col">warned in time</th>
              </tr>
            </thead>
            <tbody>
              {alarms.map((a) => (
                <tr key={a.tool}>
                  <th scope="row"><a href={`#/tool/${a.tool}`}>tool {a.tool}</a></th>
                  <td>{a.cross ?? "never"}</td>
                  <td>{a.first_alarm ?? "none"}</td>
                  <td className="num">{a.alarms}</td>
                  <td className="num">{a.false_alarms}</td>
                  <td>{a.crossed ? (a.any_in_window ? "yes" : <span className="warn">missed</span>) : "did not cross"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <Section title="Worn edges it called far too fresh" note={`${e["underestimated worn"]} of ${e["worn photos"]} worn photos were underestimated by more than 40 µm. ${e["called worn but not"]} photos were called worn that were not. These are the worst.`}>
        <div className="photos">
          {e.worst.map((m: Any) => {
            const s = value.find((v) => v.tool === m.tool)!;
            return (
              <figure key={`${m.tool}-${m.cut}`}>
                <Edge s={s} cut={m.cut} />
                <figcaption>
                  <b>Tool {m.tool}, cut {m.cut}</b>: expert {m.wear} µm ({String(m.type).replace("_", " ")}), estimate {m.average}, range {m.low} to {m.high}.{" "}
                  {m.wear > m.high ? <span className="warn">outside the range</span> : "Inside the range."}
                </figcaption>
              </figure>
            );
          })}
        </div>
      </Section>
    </>
  );
}

function Monitor() {
  const { value, error } = useResult<Any>("monitor");
  return (
    <Section title="What the monitor says about each tool" note="Share of cuts that sound unlike every training tool, of photos rejected, and of cuts with a broken channel, each against its limit.">
      {value ? (
        <div className="scroll" tabIndex={0} role="region" aria-label="Monitor">
          <table>
            <thead>
              <tr>
                <th scope="col">tool</th>
                {value[Object.keys(value)[0]!].watches.map((w: Any) => (
                  <th scope="col" className="num" key={w.watch}>
                    {w.watch} (limit {w.limit})
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries<Any>(value).map(([t, r]) => (
                <tr key={t}>
                  <th scope="row">{t}</th>
                  {r.watches.map((w: Any) => (
                    <td className="num" key={w.watch}>{w.ok ? w.value : <span className="warn">{w.value}</span>}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <NotMeasured what="drift, camera and channels" error={error} />
      )}
    </Section>
  );
}

function Edge({ s, cut }: { s: Story; cut: number }) {
  return (
    <div className="photo">
      {s.photosShipped && s.photoState[cut] === "ok" ? <img loading="lazy" src={photoUrl(s.tool, cut)} alt={`Edge of tool ${s.tool} after cut ${cut}`} /> : <div className="void">no usable photo of this cut</div>}
    </div>
  );
}

export function DataQuality(_: { index: Index }) {
  const pair = useResult<Any>("pairing_audit");
  const sens = useResult<Any>("sensor_audit");
  if (!pair.value || !sens.value) return <Waiting error={pair.error || sens.error} what="the audits" again={pair.again} />;
  const t = pair.value.total;
  return (
    <>
      <Section title="One in eight published photo pairs is wrong">
        <p className="lead wide">
          {t.published_pairs_wrong} of {t.published_pairs_checked} published pairs join a photo to a recording one cut too early. Second Look pairs by time instead.
        </p>
        <div className="scroll" tabIndex={0} role="region" aria-label="Pairing audit">
          <table>
            <thead>
              <tr>
                <th scope="col">set</th>
                <th scope="col" className="num">recordings</th>
                <th scope="col" className="num">photos</th>
                <th scope="col" className="num">paired</th>
                <th scope="col" className="num">photos without recording</th>
                <th scope="col" className="num">recordings without photo</th>
                <th scope="col" className="num">published pairs wrong</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries<Any>(pair.value.tools).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{k}</th>
                  <td className="num">{v.recordings}</td>
                  <td className="num">{v.photos}</td>
                  <td className="num">{v.paired}</td>
                  <td className="num">{v.photos_without_recording}</td>
                  <td className="num">{v.recordings_without_photo}</td>
                  <td className="num">
                    {v.published_pairs_wrong} of {v.published_pairs_checked}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <Section title="The clock in the files is not the real one">
        <p className="note">
          Timestamps were filled in evenly and suggest about 1630 Hz. The rotation of the cutter, heard in the signal, says {sens.value.true_rate_hz} Hz in 13 of 16 sets with a published speed. Set 15 turned at{" "}
          {sens.value.sets["15"].rpm_heard} rev/min, not the published {sens.value.sets["15"].published_rpm}.
        </p>
        <div className="scroll" tabIndex={0} role="region" aria-label="Sensor audit">
          <table>
            <thead>
              <tr>
                <th scope="col">set</th>
                <th scope="col" className="num">published rev/min</th>
                <th scope="col" className="num">heard rev/min</th>
                <th scope="col">broken channels (recordings)</th>
                <th scope="col">photos rejected</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries<Any>(sens.value.sets).map(([k, v]) => (
                <tr key={k}>
                  <th scope="row">{k}</th>
                  <td className="num">{v.published_rpm ?? "not given"}</td>
                  <td className="num">{v.speed_agrees === false ? <span className="warn">{v.rpm_heard}</span> : (v.rpm_heard ?? "unclear")}</td>
                  <td>{Object.entries<number>(v.bad_channels).filter(([, n]) => n > 3).map(([c, n]) => `${c.replace(":", " ")} ${n}`).join(", ") || "none to speak of"}</td>
                  <td>{Object.entries<number>(v.photo_rejections).map(([c, n]) => `${n} ${c}`).join(", ") || "none"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
      <Monitor />
      <Section title="Where the data comes from">
        <p>
          MATWI by L. De Pauw, T. Jacobs and T. Goedemé, KU Leuven, <a href="https://doi.org/10.48804/GK6LHH">doi:10.48804/GK6LHH</a>, CC BY-SA 4.0. Laboratory runs on one machine. Not a factory
          deployment. Photos here are cropped and reduced, traces are reduced to their minimum and maximum, and both stay under the same license.
        </p>
      </Section>
    </>
  );
}
