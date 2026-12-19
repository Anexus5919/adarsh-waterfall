// Close-up probe of the character: frames the body with the debug follow camera at chosen moments.
// Usage: node tools/probe.mjs [--url http://localhost:5173] [--out probe-out] [--from launch] [--to land] [--n 12]
import { chromium } from "playwright-core";
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const args = process.argv.slice(2);
const opt = (name, def) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : def;
};
const URL = opt("--url", "http://localhost:5173");
const OUT = opt("--out", "probe-out");
const FROM = opt("--from", "launch");
const TO = opt("--to", "land");
const N = parseInt(opt("--n", "12"), 10);
const W = parseInt(opt("--w", "640"), 10);
const H = parseInt(opt("--h", "480"), 10);
mkdirSync(OUT, { recursive: true });

let browser;
for (const channel of ["chrome", "msedge"]) {
  try { browser = await chromium.launch({ channel, headless: true, args: ["--use-angle=d3d11", "--ignore-gpu-blocklist"] }); break; } catch {}
}
if (!browser) throw new Error("No Chrome or Edge available");
const page = await browser.newPage({ viewport: { width: W, height: H } });
page.on("console", (m) => { if (m.type() === "error") console.log("[console] " + m.text().slice(0, 400)); });
page.on("pageerror", (e) => console.log("[pageerror] " + e.message.slice(0, 400)));
await page.goto(`${URL}/?follow&ui=0&nofx&freeze`, { waitUntil: "load" });
await page.waitForFunction(() => !!window.__adarsh, null, { timeout: 90000 });
await page.addStyleTag({ content: ".loader{display:none!important}" });
const st = await page.evaluate(() => window.__adarsh.state());
const t0 = st.times[FROM], t1 = st.times[TO];
const rows = [];
for (let i = 0; i < N; i++) {
  const t = t0 + ((t1 - t0) * i) / Math.max(1, N - 1);
  await page.evaluate((tt) => { window.__adarsh.setTime(tt); }, t);
  await page.waitForTimeout(300);
  const s = await page.evaluate(() => window.__adarsh.state());
  const name = `p${String(i).padStart(2, "0")}`;
  await page.screenshot({ path: join(OUT, `${name}.png`) });
  const w = Object.entries(s.weights).filter(([, v]) => v > 0.01).map(([k, v]) => `${k}:${v.toFixed(2)}`).join(" ");
  rows.push(`${name} t=${t.toFixed(3)} ${s.phase} morph=${s.morph.toFixed(2)} scale=${s.scale.toFixed(2)} ${w}`);
}
await browser.close();
writeFileSync(join(OUT, "probe.txt"), rows.join("\n"));
console.log(rows.join("\n"));
