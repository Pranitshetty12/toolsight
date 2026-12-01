import { readdirSync, readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { Story } from "./data";
import { CHANGE, decide, KEEP, PHOTO, replay, row, sentence, UNSURE } from "./policy";

const dir = new URL("../public/data/", import.meta.url);
const stories = readdirSync(dir)
  .filter((f) => /^tool_\d+\.json$/.test(f))
  .map((f) => JSON.parse(readFileSync(new URL(f, dir), "utf8")) as Story);

describe("the browser decides what the engine decided", () => {
  for (const s of stories) {
    it(`tool ${s.tool}: ${s.replays.length} recorded runs`, () => {
      for (const r of s.replays) {
        const mine = replay(s, r.costs, r.look, r.caution);
        expect(mine.log).toEqual(r.log);
        expect(mine.cost).toBeCloseTo(r.cost, 3);
        expect([mine.photos, mine.worn, mine.unused, mine.missed]).toEqual([r.photos, r.worn, r.unused, r.missed]);
      }
    });
  }
});

describe("state table", () => {
  const s = stories[0]!;
  it("refuses a photo from the future", () => {
    const p = s.states.photos[5]!;
    expect(() => row(s, p - 1, p)).toThrow(/can be known/);
  });
  it("covers every state exactly once", () => {
    const seen = new Set<number>();
    for (let c = 0; c < s.n; c++) for (const p of [-1, ...s.states.photos.filter((x) => x <= c)]) seen.add(row(s, c, p));
    expect(seen.size).toBe(s.states.pred.length);
  });
  it("never calls a tool safe or healthy", () => {
    for (const st of stories)
      for (let c = 0; c < st.n; c += 7)
        for (const a of [KEEP, PHOTO, CHANGE, UNSURE] as const)
          expect(sentence(st, c, -1, a)).not.toMatch(/safe|healthy|fine|good/i);
  });
  it("says can't tell when the engine gave a reason", () => {
    for (const st of stories) {
      const i = st.states.reason.findIndex((r) => st.states.reasons[r] !== "");
      if (i >= 0) expect(decide(st, i, { photo: 1, worn_cut: 4, early_cut: 0.5 }, true, 1)).toBe(UNSURE);
    }
  });
});
