// Records the signature view frame by frame with a controlled clock, so the clip is smooth however slow
// this computer is.   node scripts/clip.mjs <folder>   then   secondlook-engine: scripts/clip.py joins them.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";

const out = process.argv[2];
mkdirSync(out, { recursive: true });
const FPS = 30;
const W = 1200;
const H = 880;
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: W, height: H }, colorScheme: "light", deviceScaleFactor: 1 });

// A clock that only moves when told to: timers, animation frames, performance.now and Date all follow it.
await p.addInitScript(() => {
  let now = 0;
  let id = 1;
  let frames = new Map();
  const timers = new Map();
  performance.now = () => now;
  Object.defineProperty(DocumentTimeline.prototype, "currentTime", { get: () => now });
  const start = Date.now();
  Date.now = () => start + now;
  window.requestAnimationFrame = (f) => (frames.set(id, f), id++);
  window.cancelAnimationFrame = (k) => frames.delete(k);
  window.setTimeout = (f, ms = 0, ...a) => (timers.set(id, { at: now + ms, f, a }), id++);
  window.setInterval = (f, ms = 0, ...a) => (timers.set(id, { at: now + ms, f, a, every: ms }), id++);
  window.clearTimeout = window.clearInterval = (k) => timers.delete(k);
  window.__step = (ms) => {
    now += ms;
    for (const [k, t] of [...timers])
      if (t.at <= now) {
        if (t.every) t.at = now + t.every;
        else timers.delete(k);
        t.f(...t.a);
      }
    const due = frames;
    frames = new Map();
    for (const f of due.values()) f(now);
  };
});
// the page needs real time to load; step the fake clock until it has settled
await p.goto("http://localhost:5199/#/");
for (let i = 0; i < 60; i++) {
  await p.evaluate(() => window.__step(50));
  await new Promise((r) => globalThis.setTimeout(r, 60));
}
await p.locator("h1").waitFor();
await p.evaluate(() => {
  const s = document.createElement("style");
  s.textContent = "*{transition:none!important} header.bar{display:none!important} .sect{padding-top:20px!important}";
  document.head.append(s);
  scrollTo(0, 0);
});

let n = 0;
const frame = async (count = 1) => {
  for (let i = 0; i < count; i++) {
    await p.evaluate((ms) => window.__step(ms), 1000 / FPS);
    await p.evaluate(() => Promise.all([...document.images].map((i) => i.decode?.().catch(() => 0))));
    await p.screenshot({ path: `${out}/f${String(n++).padStart(4, "0")}.png` });
  }
};
const input = p.locator(".ruler input").first();
const cutNow = Number(await input.inputValue());
const set = (c) =>
  input.evaluate((el, v) => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, String(v));
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }, c);

// scrub in from well before, two frames a cut, easing into the stop
const from = Math.max(0, cutNow - 34);
for (let c = from; c <= cutNow; c++) {
  await set(c);
  await frame(c > cutNow - 4 ? 4 : c > cutNow - 10 ? 3 : 2);
}
await frame(26);
await p.getByRole("button", { name: "Take the photo" }).click();
await frame(80);
console.log(`${n} frames, ${(n / FPS).toFixed(1)} s, stopped at cut ${cutNow}`);
await b.close();
