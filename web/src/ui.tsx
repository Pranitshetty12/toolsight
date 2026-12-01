import { useEffect, useState, type ReactNode } from "react";
import { loadResult, loadStory, type Story } from "./data";

export function useLoad<T>(make: () => Promise<T>, key: string | number): { value: T | null; error: string; again: () => void } {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    setError("");
    setValue(null);
    make().then(
      (v) => live && setValue(v),
      (e: Error) => live && setError(e.message),
    );
    return () => {
      live = false;
    };
    // the key says when the request changes
  }, [key, n]);
  return { value, error, again: () => setN((v) => v + 1) };
}

export function useStory(tool: number) {
  const { value, error, again } = useLoad<Story>(() => loadStory(tool), tool);
  return { story: value && value.tool === tool ? value : null, error, again };
}

export const useResult = <T,>(name: string) => useLoad<T>(() => loadResult<T>(name), name);

export function Waiting({ error, what, again }: { error: string; what: string; again?: () => void }) {
  if (!error)
    return (
      <div className="ghost" role="status">
        <span className="note">Loading {what}…</span>
      </div>
    );
  return (
    <div className="sect" role="alert">
      <h2>This part could not be loaded</h2>
      <p>
        {error}. Check that the server is running and that the sample data is in <code>web/public/data</code>.
      </p>
      <div>
        <button className="btn" onClick={again ?? (() => location.reload())}>
          Try again
        </button>
      </div>
    </div>
  );
}

/** Only for results that do not exist. A file that exists and cannot be read is an error, and says so. */
export function NotMeasured({ what, error = "" }: { what: string; error?: string }) {
  if (error && !error.includes("(404)"))
    return (
      <p className="warn" role="alert">
        The results for {what} exist but could not be read: {error}.
      </p>
    );
  return (
    <p className="note">
      <b>Not measured yet:</b> {what}.
    </p>
  );
}

export function Section({ title, children, note }: { title: string; children: ReactNode; note?: ReactNode }) {
  return (
    <section className="sect">
      <div style={{ display: "grid", gap: 6 }}>
        <h2>{title}</h2>
        {note && <p className="note">{note}</p>}
      </div>
      {children}
    </section>
  );
}
