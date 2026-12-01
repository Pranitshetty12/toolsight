import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const PAGES = ["", "try", "tools", "tool/4", "camera", "agree", "costs", "replay", "report", "mistakes", "data"];
const WIDTHS = [390, 768, 1440, 1920];

async function open(page: Page, route: string) {
  await page.goto(`/#/${route}`);
  await expect(page.locator("main")).not.toContainText("Loading", { timeout: 20_000 });
}

test("the first sentence is a finding about a real tool", async ({ page }) => {
  await open(page, "");
  const h = page.locator("h1");
  await expect(h).toContainText(/tool \d+/);
  await expect(h).toContainText(/photo|cut|limit|tell/i);
  await expect(page.getByText("Did stopping to look pay?")).toBeVisible();
});

test("taking the photo opens the shutter, shows a new photo and moves the range", async ({ page }) => {
  await open(page, "");
  const img = page.locator(".photo img").first();
  const before = await img.getAttribute("src");
  const scale = page.locator(".side svg[role=img]").first();
  const said = await scale.getAttribute("aria-label");
  await page.getByRole("button", { name: "Take the photo" }).click();
  await expect(img).not.toHaveAttribute("src", before!);
  await expect(page.locator(".photo .tag").first()).toContainText("just taken");
  await expect(scale).not.toHaveAttribute("aria-label", said!);
});

test("one scrubber moves photo, trace and range together, by keyboard", async ({ page }) => {
  await open(page, "tool/4");
  const ruler = page.locator(".ruler input");
  await ruler.focus();
  const scale = page.locator(".side svg[role=img]").first();
  await page.keyboard.press("Home");
  await expect(page.locator(".traces canvas")).toHaveAttribute("aria-label", /cut 0\b/);
  const first = await scale.getAttribute("aria-label");
  await page.keyboard.press("End");
  await expect(scale).not.toHaveAttribute("aria-label", first!);
  await expect(page.locator(".traces canvas")).not.toHaveAttribute("aria-label", /cut 0\b/);
});

test("hiding the photos removes them from the past as well", async ({ page }) => {
  await open(page, "tool/4");
  await page.getByRole("button", { name: "Hide the photos" }).click();
  await expect(page.getByText("No photo taken yet")).toBeVisible();
  await expect(page.locator(".ruler path[fill='var(--saw)']")).toHaveCount(0);
});

test("the landing game can be played to the end and shows three costs", async ({ page }) => {
  await open(page, "try");
  await expect(page.locator("main")).toContainText("Would you stop?");
  await page.getByRole("button", { name: "Pay 1 for a photo" }).click();
  await page.getByRole("button", { name: "Change the tool" }).click();
  const table = page.getByRole("region", { name: "Costs compared" });
  for (const who of ["You", "Look policy", "Photo every 10th cut"]) await expect(table).toContainText(who);
  await expect(page.locator("main")).toContainText(/crossed 200 µm at cut \d+/);
  await page.getByRole("button", { name: "Try the second tool" }).click();
  await expect(page.locator("main")).toContainText("Would you stop?");
});

test("the truth stays hidden until the game is over", async ({ page }) => {
  await open(page, "try");
  await expect(page.locator("main")).not.toContainText(/crossed/);
  await expect(page.locator("main")).not.toContainText("expert’s measurement");
});

test("changing a cost replays every tool", async ({ page }) => {
  await open(page, "costs");
  const cell = page.getByRole("region", { name: "Cost of each rule" });
  const before = await cell.textContent();
  const knob = page.getByLabel(/Each cut made with a worn tool/);
  await knob.focus();
  await page.keyboard.press("End");
  await expect(cell).not.toHaveText(before!);
  await page.getByRole("button", { name: /preregistered costs/ }).click();
  await expect(cell).toHaveText(before!);
});

test("a mistake can be opened", async ({ page }) => {
  await open(page, "mistakes");
  await expect(page.locator("main")).toContainText("Worn edges it called far too fresh");
  await page.getByRole("region", { name: "False alarms" }).getByRole("link").first().click();
  await expect(page).toHaveURL(/#\/tool\/\d+/);
});

test("the report says where the policy loses", async ({ page }) => {
  await open(page, "report");
  await expect(page.locator("main")).toContainText("sensor alarm");
  await expect(page.locator("main")).toContainText("Does fusion earn its place?");
  await expect(page.locator("main")).toContainText("It did worse there");
  await expect(page.locator("main")).toContainText("photo of another tool");
  await expect(page.locator("main")).not.toContainText("Not measured yet");
  await expect(page.locator("main")).not.toContainText("could not be read");
  await expect(page.locator("main")).not.toContainText("NaN");
  await expect(page.locator("main")).not.toContainText("undefined");
});

test("no page calls a tool safe or healthy", async ({ page }) => {
  for (const p of PAGES) {
    await open(page, p);
    const text = (await page.locator("main").innerText()).toLowerCase();
    expect(text).not.toMatch(/\b(tool is (safe|healthy|fine|good)|healthy|safe to)\b/);
  }
});

test("the palette goes to a tool by keyboard alone", async ({ page }) => {
  await open(page, "");
  await page.keyboard.press("Control+k");
  await page.keyboard.type("tool 5");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/#\/tool\/5/);
});

test("an unknown tool and an unknown page say what to do", async ({ page }) => {
  await open(page, "tool/99");
  await expect(page.locator("main")).toContainText("There is no tool 99 here");
  await open(page, "nowhere");
  await expect(page.locator("main")).toContainText("There is no page here");
});

test("a missing file gives an error with a way back", async ({ page }) => {
  await page.route("**/data/results/development.json", (r) => r.fulfill({ status: 500 }));
  await page.goto("/#/report");
  await expect(page.getByRole("alert")).toContainText("could not be loaded");
  await page.unroute("**/data/results/development.json");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.locator("main")).toContainText("Does fusion earn its place?");
});

for (const width of WIDTHS)
  test(`nothing runs off the page at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const p of PAGES) {
      await open(page, p);
      const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      expect(over, p).toBeLessThanOrEqual(0);
    }
  });

for (const theme of ["light", "dark"] as const)
  test(`accessibility, ${theme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: theme, reducedMotion: "reduce" });
    for (const p of PAGES) {
      await open(page, p);
      const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      expect(r.violations.map((v) => `${p}: ${v.id} ${v.nodes[0]?.target}`)).toEqual([]);
    }
  });

test("reduced motion swaps the photo without an animation", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, "");
  await page.getByRole("button", { name: "Take the photo" }).click();
  const clip = await page.locator(".photo img").first().evaluate((el) => (el as HTMLElement).style.clipPath);
  expect(clip === "" || clip === "none").toBe(true);
});

test("scrubbing stays smooth and nothing is drawn at rest", async ({ page }) => {
  await open(page, "tool/4");
  const worst = await page.evaluate(async () => {
    const input = document.querySelector<HTMLInputElement>(".ruler input")!;
    const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    let last = performance.now();
    let gap = 0;
    for (let c = 0; c < 100; c++) {
      set.call(input, String(c));
      input.dispatchEvent(new Event("input", { bubbles: true }));
      await new Promise((r) => requestAnimationFrame(r));
      const now = performance.now();
      if (c > 3) gap = Math.max(gap, now - last);
      last = now;
    }
    return gap;
  });
  console.log(`worst frame gap while scrubbing: ${worst.toFixed(1)} ms`);
  expect(worst).toBeLessThan(120);
  const drawn = await page.evaluate(async () => {
    await new Promise((r) => setTimeout(r, 900));
    let n = 0;
    const real = CanvasRenderingContext2D.prototype.clearRect;
    CanvasRenderingContext2D.prototype.clearRect = function (...a) {
      n++;
      return real.apply(this, a);
    };
    await new Promise((r) => setTimeout(r, 800));
    CanvasRenderingContext2D.prototype.clearRect = real;
    return n;
  });
  expect(drawn).toBe(0);
});

test("a review without a database says what to do", async ({ page }) => {
  await open(page, "tool/4");
  await page.getByRole("button", { name: "It was wrong" }).click();
  await expect(page.getByText(/docker compose up/)).toBeVisible();
});

test("a review is sent once with the cut it is about", async ({ page }) => {
  const sent: unknown[] = [];
  await page.route("**/api/reviews", async (r) => {
    sent.push(r.request().postDataJSON());
    await r.fulfill({ status: 201, json: { id: 1 } });
  });
  await open(page, "tool/4");
  await page.locator(".ruler input").focus();
  await page.keyboard.press("Home");
  await page.getByLabel("Wear you measured, µm").fill("120");
  await page.getByRole("button", { name: "Record it" }).click();
  await expect(page.getByText("Recorded for tool 4, cut 0.")).toBeVisible();
  expect(sent).toHaveLength(1);
  expect(sent[0]).toMatchObject({ tool: 4, cut: 0, wear_um: 120, verdict: null });
});
