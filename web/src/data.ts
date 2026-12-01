/** The files the engine exports, and how to read them. Nothing here computes a result. */

export interface Costs {
  photo: number;
  worn_cut: number;
  early_cut: number;
}

export interface States {
  photos: number[];
  pred: number[];
  low: number[];
  high: number[];
  pNow: number[];
  pSoon: number[];
  first: number[];
  mid: number[];
  last: number[];
  disagree: number[];
  reasons: string[];
  reason: number[];
  worn: number[];
  useful: number[];
  wornAfter: number[];
  usefulAfter: number[];
  points: number;
  window: number;
}

export interface Replay {
  caution: number;
  costs: Costs;
  look: "policy" | "never" | "always" | "every";
  cost: number;
  photos: number;
  changeAt: number | null;
  worn: number;
  unused: number;
  missed: boolean;
  log: [number, string][];
}

export interface Story {
  tool: number;
  role: "development" | "final";
  material: string;
  caution: number;
  trainedOn: number[];
  n: number;
  limit: number;
  cross: number | null;
  wear: (number | null)[];
  wearType: string[];
  time: string[];
  photoState: string[];
  sharpness: (number | null)[];
  dead: string[];
  sensor: (number | null)[];
  photo: (number | null)[];
  opencv: (number | null)[];
  cutModel: (number | null)[];
  push: number[][];
  pushNames: string[];
  gapLimit: number;
  inflate: number;
  states: States;
  replays: Replay[];
  trace?: { buckets: number; channels: string[]; scale: number[]; region: [number, number][] };
  photosShipped: boolean;
  heat?: { cut: number; grid: number[]; cols: number; rows: number }[];
}

export interface ToolRow {
  tool: number;
  role: "development" | "final";
  material: string;
  n: number;
  cross: number | null;
  limit: number;
  caution: number;
  photosShipped: boolean;
}

export type Trust = Record<string, { inside: number; photos: number; tools: number }>;

export interface Index {
  tools: ToolRow[];
  landing: { rule: string; right: number; wrong: number; costs: Record<string, number> };
  costs: Costs;
  attribution: string;
  trust?: Trust;
  trustFinal?: Trust;
}

const cache = new Map<string, Promise<unknown>>();

export function load<T>(path: string): Promise<T> {
  let hit = cache.get(path);
  if (!hit) {
    hit = fetch(`/data/${path}`).then((r) => {
      if (!r.ok) throw new Error(`${path} could not be loaded (${r.status})`);
      return r.json();
    });
    hit.catch(() => cache.delete(path));
    cache.set(path, hit);
  }
  return hit as Promise<T>;
}

export const pad = (n: number, w = 2) => String(n).padStart(w, "0");

/** Numbers always; photos and traces only for the tools whose media ship. */
export async function loadStory(tool: number): Promise<Story> {
  const key = `story ${tool}`;
  let hit = cache.get(key) as Promise<Story> | undefined;
  if (!hit) {
    hit = Promise.all([load<Story>(`tool_${pad(tool)}.json`), loadIndex()]).then(async ([s, index]) => {
      const ships = index.tools.find((t) => t.tool === tool)?.photosShipped;
      const media = ships ? await load<Partial<Story>>(`media_${pad(tool)}.json`) : { photosShipped: false };
      return { ...s, ...media } as Story;
    });
    hit.catch(() => cache.delete(key));
    cache.set(key, hit);
  }
  return hit;
}
export const loadIndex = () => load<Index>("index.json");
export const loadResult = <T,>(name: string) => load<T>(`results/${name}.json`);

const traces = new Map<number, Promise<Int8Array>>();
export function loadTrace(tool: number): Promise<Int8Array> {
  let hit = traces.get(tool);
  if (!hit) {
    hit = fetch(`/data/trace_${pad(tool)}.bin`).then(async (r) => {
      if (!r.ok) throw new Error("the sound trace could not be loaded");
      return new Int8Array(await r.arrayBuffer());
    });
    traces.set(tool, hit);
  }
  return hit;
}

export const photoUrl = (tool: number, cut: number) => `/data/photos/t${pad(tool)}_c${pad(cut, 3)}.webp`;

const warm = new Set<string>();
/** Photos near the scrubber are fetched ahead so they never pop in. */
export function preload(s: Story, cuts: number[]) {
  if (!s.photosShipped) return;
  for (const c of cuts) {
    if (s.photoState[c] !== "ok") continue;
    const url = photoUrl(s.tool, c);
    if (warm.has(url)) continue;
    warm.add(url);
    const img = new Image();
    img.decoding = "async";
    img.src = url;
  }
}
