import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { loadIndex, type Costs, type Index } from "./data";
import { Try } from "./Landing";
import { DataQuality, Mistakes, Report } from "./report";
import { Agreement, Camera, CostExplorer, Findings, LiveReplay, Tools, ToolStory } from "./screens";
import { useLoad, Waiting } from "./ui";

const NAV: [string, string][] = [
  ["", "Findings"],
  ["try", "Would you stop?"],
  ["tools", "Tools"],
  ["camera", "Camera"],
  ["agree", "Agreement"],
  ["costs", "Costs"],
  ["replay", "Replay"],
  ["report", "Report"],
  ["mistakes", "Mistakes"],
  ["data", "Data"],
];

const read = () => location.hash.replace(/^#\/?/, "");

function useRoute() {
  const [r, set] = useState(read);
  useEffect(() => {
    const on = () => {
      set(read());
      scrollTo(0, 0);
      document.getElementById("main")?.focus({ preventScroll: true });
    };
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return r;
}

function Theme() {
  const dark = () => (document.documentElement.dataset.theme ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
  const [on, set] = useState(dark);
  const flip = () => {
    const next = on ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* a private window forgets, which is fine */
    }
    set(!on);
  };
  return (
    <button className="btn quiet" onClick={flip}>
      {on ? "Light" : "Dark"}
    </button>
  );
}

function Palette({ index }: { index: Index }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const [at, setAt] = useState(0);
  const items = [
    ...NAV.map(([to, n]) => ({ n, to: `#/${to}` })),
    ...index.tools.map((t) => ({ n: `Tool ${t.tool}, ${t.material === "CK45" ? "steel" : "stainless"}`, to: `#/tool/${t.tool}` })),
  ].filter((i) => i.n.toLowerCase().includes(q.toLowerCase()));
  const open = useCallback(() => {
    setQ("");
    setAt(0);
    ref.current?.showModal();
  }, []);
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const typing = /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName);
      if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        open();
      }
    };
    addEventListener("keydown", on);
    return () => removeEventListener("keydown", on);
  }, [open]);
  const pick = (to?: string) => {
    if (!to) return;
    ref.current?.close();
    location.hash = to;
  };
  return (
    <>
      <button className="btn quiet" onClick={open} aria-keyshortcuts="Control+K">
        Go to
      </button>
      <dialog ref={ref} aria-label="Go to a page or tool" onClick={(e) => e.target === ref.current && ref.current?.close()}>
        <input
          autoFocus
          value={q}
          placeholder="A page or a tool number"
          aria-label="Find a page or a tool"
          role="combobox"
          aria-expanded="true"
          aria-controls="palette"
          aria-activedescendant={items[at] ? `go-${at}` : undefined}
          onChange={(e) => {
            setQ(e.target.value);
            setAt(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") setAt((v) => Math.min(items.length - 1, v + 1));
            else if (e.key === "ArrowUp") setAt((v) => Math.max(0, v - 1));
            else if (e.key === "Enter") pick(items[at]?.to);
            else return;
            e.preventDefault();
          }}
        />
        <ul id="palette" role="listbox" aria-label="Matches">
          {items.map((i, k) => (
            <li key={i.to} role="presentation">
              <button id={`go-${k}`} role="option" aria-selected={k === at} tabIndex={-1} onClick={() => pick(i.to)}>
                {i.n}
              </button>
            </li>
          ))}
          {!items.length && <li className="small" style={{ padding: 10 }}>Nothing matches. Try a tool number such as {index.tools[0]?.tool}.</li>}
        </ul>
      </dialog>
    </>
  );
}

export function App() {
  const route = useRoute();
  const { value: index, error, again } = useLoad<Index>(loadIndex, "index");
  const [costs, setCosts] = useState<Costs | null>(null);
  const [head, tail] = route.split("/");
  const c = costs ?? index?.costs;
  useEffect(() => {
    const name = NAV.find(([k]) => k === head)?.[1] ?? (head === "tool" ? `Tool ${tail}` : "");
    document.title = name && name !== "Findings" ? `${name}, Second Look` : "Second Look";
  }, [head, tail]);
  let body: ReactNode = <Waiting error={error} what="the results" again={again} />;
  if (index && c) {
    const pages: Record<string, ReactNode> = {
      "": <Findings index={index} costs={c} />,
      try: <Try index={index} costs={index.costs} />,
      tools: <Tools index={index} costs={c} />,
      tool: <ToolStory index={index} tool={Number(tail)} costs={c} />,
      camera: <Camera index={index} />,
      agree: <Agreement index={index} />,
      costs: <CostExplorer index={index} costs={c} setCosts={setCosts} />,
      replay: <LiveReplay index={index} costs={c} />,
      report: <Report index={index} />,
      mistakes: <Mistakes index={index} costs={c} />,
      data: <DataQuality index={index} />,
    };
    body = pages[head ?? ""] ?? (
      <div className="sect">
        <h1 className="lead">There is no page here</h1>
        <p>
          <a href="#/">Go to the findings</a>.
        </p>
      </div>
    );
  }
  return (
    <div className="page">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>
        Skip to the content
      </a>
      <header className="bar">
        <a className="brand" href="#/">
          <img src="/mark.svg" width="26" height="26" alt="" />
          Second Look
        </a>
        <nav aria-label="Pages">
          {NAV.map(([to, n]) => (
            <a key={to} href={`#/${to}`} aria-current={head === to || (to === "tools" && head === "tool") ? "page" : undefined}>
              {n}
            </a>
          ))}
        </nav>
        {index && <Palette index={index} />}
        <Theme />
      </header>
      <main id="main" tabIndex={-1} style={{ outline: "none" }}>
        {body}
      </main>
      <footer className="small">
        <span>Decision support on recorded laboratory data. It never controls a machine and it never says a tool is safe.</span>
        <span>{index?.attribution}</span>
      </footer>
    </div>
  );
}
