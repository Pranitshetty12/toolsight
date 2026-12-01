/**
 * The same decision rule as engine/src/secondlook/policy.py, so costs can be edited without a server.
 * The unit tests replay every exported run and require the identical log.
 */
import type { Costs, Story } from "./data";

export type Action = "KEEP CUTTING" | "TAKE A PHOTO" | "CHANGE TOOL" | "CAN'T TELL";
export const KEEP = "KEEP CUTTING";
export const PHOTO = "TAKE A PHOTO";
export const CHANGE = "CHANGE TOOL";
export const UNSURE = "CAN'T TELL";
const UNSURE_GAP = 10;

const offsets = new WeakMap<Story, { start: number[]; seen: number[] }>();

function layout(s: Story) {
  let hit = offsets.get(s);
  if (!hit) {
    const start: number[] = [];
    const seen: number[] = [];
    let at = 0;
    let k = 0;
    for (let c = 0; c < s.n; c++) {
      while (k < s.states.photos.length && s.states.photos[k]! <= c) k++;
      start.push(at);
      seen.push(k);
      at += 1 + k;
    }
    hit = { start, seen };
    offsets.set(s, hit);
  }
  return hit;
}

/** Row of the state table for a cut and the last photo taken (-1: none). */
export function row(s: Story, cut: number, photoCut: number): number {
  const { start, seen } = layout(s);
  if (photoCut < 0) return start[cut]!;
  const k = s.states.photos.indexOf(photoCut);
  if (k < 0 || k >= seen[cut]!) throw new Error(`no photo of cut ${photoCut} can be known at cut ${cut}`);
  return start[cut]! + 1 + k;
}

export interface Prices {
  keep: number;
  photo: number;
  change: number;
}

export function prices(s: Story, i: number, costs: Costs, caution: number): Prices {
  const t = s.states;
  const worn = costs.worn_cut * caution;
  let after = 0;
  for (let j = 0; j < t.points; j++) {
    const k = i * t.points + j;
    after += Math.min(worn * t.wornAfter[k]!, costs.early_cut * t.usefulAfter[k]!);
  }
  return {
    keep: worn * t.worn[i]!,
    change: costs.early_cut * t.useful[i]!,
    photo: costs.photo + after / t.points,
  };
}

export function decide(s: Story, i: number, costs: Costs, canLook: boolean, caution: number): Action {
  if (s.states.reason[i] !== s.states.reasons.indexOf("")) return UNSURE;
  const p = prices(s, i, costs, caution);
  // ties go to keeping, as in the engine
  let best: Action = KEEP;
  let price = p.keep;
  if (canLook && p.photo < price) [best, price] = [PHOTO, p.photo];
  if (p.change < price) best = CHANGE;
  return best;
}

export interface Run {
  photos: number;
  changeAt: number | null;
  worn: number;
  unused: number;
  missed: boolean;
  cost: number;
  log: [number, Action][];
}

export function settle(s: Story, costs: Costs, changeAt: number | null, photos: number): Omit<Run, "log"> {
  const last = changeAt ?? s.n - 1;
  const worn = s.cross === null ? 0 : Math.max(0, last - s.cross + 1);
  const end = s.cross ?? s.n;
  const unused = changeAt === null ? 0 : Math.max(0, end - 1 - last);
  return {
    photos,
    changeAt,
    worn,
    unused,
    missed: s.cross !== null && (changeAt === null || changeAt >= s.cross),
    cost: costs.photo * photos + costs.worn_cut * worn + costs.early_cut * unused,
  };
}

export function replay(
  s: Story,
  costs: Costs,
  look: "policy" | "never" | "always" | "every" = "policy",
  caution = s.caution,
): Run {
  const usable = new Set(s.states.photos);
  const log: [number, Action][] = [];
  let last = -1;
  let photos = 0;
  let lastUnsure = -UNSURE_GAP;
  for (let c = 0; c < s.n; c++) {
    let looked = false;
    const take = () => {
      photos++;
      looked = true;
      if (usable.has(c)) last = c;
      log.push([c, PHOTO]);
    };
    if (look === "always" || (look === "every" && c % 10 === 9)) take();
    let action: Action;
    for (;;) {
      const i = row(s, c, last);
      action = decide(s, i, costs, look === "policy" && !looked, caution);
      if (action === UNSURE) {
        log.push([c, UNSURE]);
        if (look === "policy" && !looked && c - lastUnsure >= UNSURE_GAP) {
          lastUnsure = c;
          action = PHOTO;
        } else {
          const p = prices(s, i, costs, caution);
          action = p.keep <= p.change ? KEEP : CHANGE;
        }
      }
      if (action !== PHOTO) break;
      take();
    }
    if (action === CHANGE) {
      log.push([c, CHANGE]);
      return { ...settle(s, costs, c, photos), log };
    }
  }
  return { ...settle(s, costs, null, photos), log };
}

/** Last usable photo among those taken, at or before a cut. */
export function lastPhoto(s: Story, taken: number[], cut: number): number {
  let best = -1;
  for (const c of taken) if (c <= cut && c > best && s.photoState[c] === "ok" && s.states.photos.includes(c)) best = c;
  return best;
}

const um = (v: number) => `${Math.round(v)} µm`;

/** One sentence for one state. Filled only with numbers from the model. */
export function sentence(s: Story, cut: number, photoCut: number, action: Action): string {
  const i = row(s, cut, photoCut);
  const t = s.states;
  const name = `tool ${s.tool}`;
  if (action === UNSURE) return `Can’t tell with ${name}: ${t.reasons[t.reason[i]!]}.`;
  if (action === CHANGE) {
    return t.pNow[i]! >= 50
      ? `Change ${name}: the ${s.limit} µm limit is likely passed (${t.pNow[i]}%), estimated at ${um(t.pred[i]!)}.`
      : `Change ${name}: ${t.pNow[i]}% likely to be past ${s.limit} µm, and at these costs that is too much to carry on.`;
  }
  if (action === PHOTO) {
    const now = s.sensor[cut];
    if (photoCut < 0) return `Stop and look at ${name}: the sensors say ${um(now ?? t.pred[i]!)} and no photo has been taken yet.`;
    const age = cut - photoCut;
    const then = s.sensor[photoCut];
    const moved = now != null && then != null ? Math.round(now - then) : 0;
    const heard = Math.abs(moved) >= 10 ? `the sensors moved ${Math.abs(moved)} µm ${moved > 0 ? "up" : "down"}` : "the sensors barely changed";
    return `Stop and look at ${name}: ${heard} and the last photo is ${age} cut${age === 1 ? "" : "s"} old.`;
  }
  return `Keep cutting with ${name}: ${t.pNow[i]}% likely to be past ${s.limit} µm now, so going on is the cheaper choice for the moment.`;
}

export function answers(s: Story, cut: number, photoCut: number, action: Action) {
  const i = row(s, cut, photoCut);
  const t = s.states;
  const far = (v: number) => (v > 40 ? "more than 40" : String(v));
  const gap = photoCut >= 0 && s.sensor[photoCut] != null && s.photo[photoCut] != null ? s.sensor[photoCut]! - s.photo[photoCut]! : null;
  return {
    now: `Worn to about ${um(t.pred[i]!)}, somewhere between ${Math.round(t.low[i]!)} and ${um(t.high[i]!)}.`,
    next:
      t.first[i]! > 40
        ? `The limit is not in sight within 40 cuts.`
        : t.first[i] === 0
          ? `It may already be at the limit; the middle guess is ${far(t.mid[i]!)} cuts away.`
          : `The limit is ${far(t.mid[i]!)} cuts away as a middle guess, from ${far(t.first[i]!)} to ${far(t.last[i]!)}.`,
    look: action === PHOTO ? "A photo is worth its price right now." : action === UNSURE ? "The evidence is not good enough to price a look." : "A photo would cost more than it is expected to save.",
    why:
      gap === null
        ? "Only the sensors have been consulted."
        : t.disagree[i]
          ? `Sensors and photo differ by ${um(Math.abs(gap))}, more than the ${um(s.gapLimit)} expected, so the range is widened.`
          : `Sensors and photo differ by ${um(Math.abs(gap))}, within the ${um(s.gapLimit)} expected.`,
  };
}
