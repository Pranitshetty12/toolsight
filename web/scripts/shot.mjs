// node scripts/shot.mjs <out folder> <width> <theme> <route...>: screenshots for review.
import { chromium } from "@playwright/test";
const [out, width, theme, ...routes] = process.argv.slice(2);
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: Number(width), height: Number(width) < 500 ? 844 : 900 }, colorScheme: theme });
const errors = [];
p.on("console", (m) => m.type() === "error" && errors.push(m.text()));
p.on("pageerror", (e) => errors.push(String(e)));
for (const r of routes) {
  await p.goto(`http://localhost:5199/#/${r === "home" ? "" : r}`);
  await p.reload();
  await p.waitForTimeout(1800);
  await p.screenshot({ path: `${out}/${r.replace("/", "_")}_${width}_${theme}.png`, fullPage: process.env.FULL === "1" });
  const over = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  console.log(r, "overflow", over);
}
console.log("errors", errors.slice(0, 5));
await b.close();
