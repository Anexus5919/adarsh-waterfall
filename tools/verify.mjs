// Browser verification: opens the site in real Chrome/Edge, checks for console errors, measures FPS,
// screenshots the story at fixed times and several viewport sizes, and checks the dot alignment.
// Usage: node tools/verify.mjs [--url http://localhost:5173] [--out verify-out] [--quick]
import { chromium } from "playwright-core";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const args = process.argv.slice(2);
const opt = (name, def) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : def;
};
const URL = opt("--url", "http://localhost:5173");
const OUT = opt("--out", "verify-out");
const QUICK = args.includes("--quick");
mkdirSync(OUT, { recursive: true });

const VIEWPORTS = QUICK
  ? [{ name: "desktop", width: 1600, height: 900 }]
  : [
      { name: "desktop", width: 1600, height: 900 },
      { name: "laptop", width: 1280, height: 800 },
      { name: "square", width: 1180, height: 900 },
      { name: "tablet", width: 900, height: 1000 },
      { name: "phone", width: 400, height: 860 },
    ];

async function launch() {
  for (const channel of ["chrome", "msedge"]) {
    try {
      return await chromium.launch({ channel, headless: true, args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"] });
    } catch (e) {
      console.warn(`could not launch ${channel}: ${e.message.split("\n")[0]}`);
    }
  }
  throw new Error("No Chrome or Edge available");
}

const report = { url: URL, viewports: [] };
const browser = await launch();
try {
  for (const vp of VIEWPORTS) {
    const page = await browser.newPage({ viewport: { width: vp.width, height: vp.height } });
    const errors = [];
    page.on("console", (m) => {
      if (m.type() === "error" || m.type() === "warning") errors.push(`[${m.type()}] ${m.text()}`);
      if (m.text().startsWith("[timeline]")) errors.push(`[info] ${m.text().split("\n")[0]}`);
    });
    page.on("pageerror", (e) => errors.push(`[pageerror] ${e.message}`));
    page.on("response", (r) => { if (r.status() >= 400) errors.push(`[http ${r.status()}] ${r.url()}`); });

    const t0 = Date.now();
    await page.goto(URL, { waitUntil: "load" });
    await page.waitForFunction(() => !!window.__adarsh, null, { timeout: 90000 });
    const loadMs = Date.now() - t0;
    const state = await page.evaluate(() => window.__adarsh.state());
    const times = state.times;

    // FPS over 3 s while playing
    const fps = await page.evaluate(
      () =>
        new Promise((res) => {
          let n = 0;
          const start = performance.now();
          const tick = () => {
            n++;
            if (performance.now() - start < 3000) requestAnimationFrame(tick);
            else res((n * 1000) / (performance.now() - start));
          };
          requestAnimationFrame(tick);
        }),
    );

    // pause the story and jump to key moments
    await page.evaluate(() => {
      const btn = [...document.querySelectorAll(".controls button")].find((b) => b.textContent === "Pause");
      btn?.click();
    });
    const T = state.flight.T;
    const shots = QUICK
      ? [["slide", (times.touchdown + times.lip) / 2], ["flight", times.launch + 0.5 * T], ["final", times.end + 0.2]]
      : [
          ["entry", times.start + 0.35],
          ["touchdown", times.touchdown + 0.15],
          ["slide", (times.touchdown + times.lip) / 2],
          ["lip", times.lip + 0.25],
          ["ledge", times.ledge + 0.1],
          ["launch", times.launch + 0.05],
          ["flight-25", times.launch + 0.25 * T],
          ["flight-55", times.launch + 0.55 * T],
          ["flight-80", times.launch + 0.8 * T],
          ["flight-95", times.launch + 0.95 * T],
          ["land", times.land + 0.05],
          ["final", times.end + 0.2],
        ];
    const files = [];
    const samples = [];
    for (const [name, t] of shots) {
      await page.evaluate((tt) => window.__adarsh.setTime(tt), t);
      await page.waitForTimeout(450);
      const s = await page.evaluate(() => window.__adarsh.state());
      samples.push({ name, t: +t.toFixed(3), phase: s.phase, pos: s.position.map((v) => +v.toFixed(3)), morph: +s.morph.toFixed(3) });
      const file = join(OUT, `${vp.name}-${name}.png`);
      await page.screenshot({ path: file });
      files.push(file);
    }
    const final = await page.evaluate(() => window.__adarsh.state());
    const d = final.position.map((v, i) => v - final.dotCentre[i]);
    const dotError = Math.hypot(...d);

    report.viewports.push({ ...vp, loadMs, fps: +fps.toFixed(1), dotError: +dotError.toFixed(5), flight: state.flight, times, samples, errors, files });
    console.log(`${vp.name}: load ${loadMs} ms, ${fps.toFixed(1)} fps, dot error ${dotError.toFixed(5)}, ${errors.length} console messages`);
    for (const e of errors.slice(0, 12)) console.log("   " + e.slice(0, 300));
    await page.close();
  }
} finally {
  await browser.close();
}
writeFileSync(join(OUT, "report.json"), JSON.stringify(report, null, 2));
console.log(`report: ${join(OUT, "report.json")}`);
